"""Browser pages. Routes stay thin: they parse input, call a service and render."""

from __future__ import annotations

import json
import logging
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from sqlalchemy import select

from sentinel import mail
from sentinel.config import BASE_DIR, get_settings
from sentinel.db.models import ApiToken, Result, Role, Run, User
from sentinel.engine import connections as cx
from sentinel.engine import local_models as lm
from sentinel.engine.evaluator import DEFAULT_THRESHOLD, METRICS
from sentinel.errors import AppError, Invalid, NotFound
from sentinel.providers.registry import available_targets, describe_providers, stays_here
from sentinel.security import (
    authenticate,
    can,
    create_user,
    end_all_sessions,
    end_session,
    find_by_password,
    hash_password,
    issue_api_token,
    limiter,
    normalise_email,
    require,
    start_session,
)
from sentinel.services import (
    audit,
    brain,
    documents,
    password_reset,
    playground,
    projects,
    reports,
    reviews,
    runs,
    sample,
    signup,
    stats,
)
from sentinel.web.deps import COOKIE, DbDep, FormUser, Page, UserDep, redirect, render

logger = logging.getLogger(__name__)
router = APIRouter(include_in_schema=False)
Text = Annotated[str, Form()]
Names = Annotated[list[str], Form()]


def _ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _lines(value: str) -> list[str]:
    return [line.strip() for line in value.splitlines() if line.strip()]


def _int(value: str, name: str) -> int | None:
    value = value.strip()
    if not value:
        return None
    if not value.isdecimal() or len(value) > 6:
        raise Invalid(f"{name} must be a whole number.")
    return int(value)


def _index(value: str, default: int = -1) -> int:
    return int(value) if value.isdecimal() and len(value) <= 6 else default


def _date(value: str) -> date | None:
    try:
        # A day is added to an end date, which the last possible date has no room for.
        return min(date.fromisoformat(value), date.max - timedelta(days=1)) if value else None
    except ValueError:
        raise Invalid("Enter dates as YYYY-MM-DD.") from None


def _short_model(row: dict[str, Any]) -> str:
    return str(row["model"]).removeprefix(f"{stats.EXTERNAL}: ")


def _periods() -> list[tuple[str, str]]:
    today = datetime.now(UTC).date()
    recent = [(f"{n} days", (today - timedelta(days=n - 1)).isoformat()) for n in (7, 30, 90)]
    return [("All time", ""), *recent]


# --- Sign in ------------------------------------------------------------------------------


@router.get("/login")
def login_page(request: Request, db: DbDep) -> Response:
    return render(request, "login.html", no_accounts=signup.is_first(db))


@router.post("/login")
def login(request: Request, db: DbDep, email: Text = "", password: Text = "") -> Response:
    limiter.hit(f"login:{_ip(request)}", get_settings().rate_limit_login)
    user = find_by_password(db, email, password)
    if user and user.pending:  # told only to someone who knows the password
        message = "Your account is waiting for an administrator to approve it."
        return render(request, "login.html", status_code=403, error=message, email=email[:254])
    if user is None or not user.active:
        audit.record(db, None, "login.failed", label="not signed in")
        message = "That email and password do not match an active account."
        return render(
            request,
            "login.html",
            status_code=401,
            error=message,
            email=email[:254],
            no_accounts=signup.is_first(db),
        )
    audit.record(db, user, "login.succeeded")
    return _signed_in(db, user, redirect("/"))


def _signed_in(db: DbDep, user: User, response: Response) -> Response:
    token = start_session(db, user)
    settings = get_settings()
    response.set_cookie(
        COOKIE,
        token,
        max_age=settings.session_hours * 3600,
        httponly=True,
        samesite="lax",
        secure=settings.secure_cookies,
    )
    return response


def _on_this_computer(request: Request) -> bool:
    """True for someone using the server's own browser, and never for a visitor via a proxy."""
    local = {"127.0.0.1", "::1", "localhost"}
    proxied = any(h in request.headers for h in ("x-forwarded-for", "x-real-ip", "forwarded"))
    return _ip(request) in local and request.url.hostname in local and not proxied


def _signup_state(request: Request, db: DbDep) -> str:
    if signup.is_first(db):
        # On a network, whoever came first would own the server.
        return "first" if _on_this_computer(request) else "server"
    return "open" if get_settings().allow_signup else "closed"


@router.get("/signup")
def signup_page(request: Request, db: DbDep) -> Response:
    return render(request, "signup.html", state=_signup_state(request, db))


@router.post("/signup")
def sign_up(
    request: Request,
    db: DbDep,
    later: BackgroundTasks,
    name: Text = "",
    email: Text = "",
    password: Text = "",
    repeat: Text = "",
) -> Response:
    limiter.hit(f"signup:{_ip(request)}", get_settings().rate_limit_login)
    state = _signup_state(request, db)
    if state in ("server", "closed"):
        return render(request, "signup.html", status_code=403, state=state)
    try:
        if state == "first":
            user = signup.create_first(db, name, email, password, repeat)
            welcome = f"Welcome, {user.name}. You are the administrator."
            return _signed_in(db, user, redirect("/", welcome))
        checked = signup.check_request(db, name, email, password, repeat)
    except Invalid as exc:
        return render(
            request,
            "signup.html",
            status_code=422,
            state=state,
            error=str(exc),
            name=name[:120],
            email=email[:254],
        )
    later.add_task(signup.store_request, *checked)
    return render(request, "signup.html", state="sent")


@router.post("/logout")
def logout(request: Request, user: FormUser, db: DbDep) -> Response:
    end_session(db, request.cookies.get(COOKIE, ""))
    audit.record(db, user, "logout")
    response = redirect("/login")
    response.delete_cookie(COOKIE)
    return response


@router.get("/forgot-password")
def forgot_page(request: Request) -> Response:
    return render(request, "forgot.html", available=not mail.missing_settings())


@router.post("/forgot-password")
def forgot(request: Request, later: BackgroundTasks, email: Text = "") -> Response:
    limiter.hit(f"reset:{_ip(request)}", get_settings().rate_limit_login)
    if mail.missing_settings():
        return render(request, "forgot.html", status_code=503, available=False)
    error, status = "", 200
    try:
        address = normalise_email(email)
        mail.check()  # tried for every address, so an outage says nothing about the account
    except Invalid as exc:
        error, status = str(exc), 422
    except mail.MailError as exc:
        logger.error("mail_server_unavailable", extra={"reason": str(exc)})
        error, status = "Email cannot be sent right now, so no reset link was sent.", 503
    if error:
        return render(
            request, "forgot.html", status, available=True, error=error, email=email[:254]
        )
    # Whether the account exists is looked up after this page is sent, so neither its words nor
    # its timing give the answer away.
    later.add_task(password_reset.deliver, address)
    return render(
        request, "forgot.html", available=True, sent=True, minutes=get_settings().reset_minutes
    )


@router.get("/reset-password")
def reset_page(request: Request, db: DbDep, token: str = "") -> Response:
    limiter.hit(f"reset:{_ip(request)}", get_settings().rate_limit_login)
    try:
        password_reset.find(db, token)
    except password_reset.InvalidLink as exc:
        return render(request, "reset.html", status_code=410, invalid=str(exc))
    return render(request, "reset.html", token=token)


@router.post("/reset-password")
def reset(
    request: Request,
    db: DbDep,
    later: BackgroundTasks,
    token: Text = "",
    password: Text = "",
    repeat: Text = "",
) -> Response:
    limiter.hit(f"reset:{_ip(request)}", get_settings().rate_limit_login)
    try:
        user = password_reset.complete(db, token, password, repeat)
    except password_reset.InvalidLink as exc:
        return render(request, "reset.html", status_code=410, invalid=str(exc))
    except Invalid as exc:
        return render(request, "reset.html", status_code=422, token=token, error=str(exc))
    if not mail.missing_settings():
        later.add_task(password_reset.confirm_by_email, user.email)
    response = redirect("/login", "Your password was changed. Sign in with the new one.")
    response.delete_cookie(COOKIE)
    return response


# --- Dashboard, runs and results ----------------------------------------------------------


@router.get("/")
def dashboard(
    request: Request,
    user: UserDep,
    db: DbDep,
    data: str = "",
    project: str = "",
    model: str = "",
    status: str = "",
    start: str = "",
    end: str = "",
) -> Response:
    data = stats.resolve_data(db, user, data)
    filters = stats.Filters(data, project, model, status, _date(start), _date(end))
    return render(
        request,
        "dashboard.html",
        page="dashboard",
        d=stats.dashboard(db, user, filters),
        f=filters,
        projects=[p for p in projects.visible(db, user) if p.is_sample == (data == "sample")],
        filtered=any([project, model, status, start, end]),
        periods=_periods(),
        values={"data": data, "project": project, "model": model, "status": status},
        summaries=stats.run_summary,
        waiting=signup.waiting(db) if can(user, Role.ADMIN) else 0,
        has_sample=any(p.is_sample for p in projects.visible(db, user)),
    )


@router.post("/sample")
def add_sample(user: FormUser, later: BackgroundTasks) -> Response:
    """Add the synthetic project. Its answers are scored in the background."""
    require(user, Role.ADMIN)
    try:
        created = sample.create()
    except (Invalid, lm.ModelUnavailable) as exc:
        return redirect("/", str(exc), kind="bad")
    later.add_task(sample.evaluate, created)
    # The second run finishes last, so its page shows when everything is ready.
    return redirect(f"/runs/{created['v2']}", "Sample data added. Scoring takes about a minute.")


@router.get("/runs")
def runs_list(
    request: Request,
    user: UserDep,
    db: DbDep,
    data: str = "",
    project: str = "",
    status: str = "",
    q: str = "",
    p: Page = 1,
) -> Response:
    data = stats.resolve_data(db, user, data)
    rows, more = stats.runs_page(
        db, user, data=data, project_id=project, status=status, search=q, page=p
    )
    return render(
        request,
        "runs.html",
        page="runs",
        rows=[(run, stats.run_summary(run)) for run in rows],
        more=more,
        p=p,
        data=data,
        project=project,
        status=status,
        q=q,
        values={"data": data, "project": project, "status": status, "q": q},
        d=stats.dashboard(db, user, stats.Filters(data, project)),
        projects=[x for x in projects.visible(db, user) if x.is_sample == (data == "sample")],
    )


@router.get("/runs/{run_id}")
def run_page(request: Request, run_id: str, user: UserDep, db: DbDep) -> Response:
    run = runs.get(db, user, run_id)
    return render(
        request,
        "run.html",
        page="runs",
        run=run,
        s=stats.run_summary(run),
        models=stats.model_rows([r for r in run.results if r.status != "pending"]),
    )


@router.get("/runs/{run_id}/status")
def run_status(run_id: str, user: UserDep, db: DbDep) -> JSONResponse:
    run = runs.get(db, user, run_id)
    s = stats.run_summary(run)
    return JSONResponse({"status": run.status, "done": s["done"], "total": s["total"]})


@router.get("/runs/{run_id}/report.{kind}")
def run_report(
    run_id: str, kind: str, user: UserDep, db: DbDep, prepared_for: str = ""
) -> Response:
    run = runs.get(db, user, run_id)
    if run.status not in ("completed", "failed"):
        raise Invalid("This run has not finished yet.")
    if kind == "pdf":
        body = reports.run_pdf(run, author=user.name, prepared_for=prepared_for[:120])
        media = "application/pdf"
    elif kind == "csv":
        body, media = reports.run_csv(run), "text/csv; charset=utf-8"
    else:
        raise NotFound("Choose a PDF or CSV report.")
    audit.record(
        db,
        user,
        "report.downloaded",
        entity="run",
        entity_id=run.id,
        project_id=run.project_id,
        format=kind,
    )
    disposition = f'attachment; filename="{reports.filename(run, kind)}"'
    return Response(body, media_type=media, headers={"Content-Disposition": disposition})


@router.get("/results/{result_id}")
def result_page(request: Request, result_id: str, user: UserDep, db: DbDep) -> Response:
    result = runs.get_result(db, user, result_id)
    again = select(Run).where(Run.parent_result_id == result.id).order_by(Run.created_at)
    parent = result.run.parent_result_id
    return render(
        request,
        "result.html",
        page="runs",
        r=result,
        run=result.run,
        reruns=list(db.scalars(again)),
        parent=db.get(Result, parent) if parent else None,
        rules=runs.describe_constraints(result.constraints),
        own=runs.started_by(result, user.id),
        names={u.id: u.name for u in db.scalars(select(User))},
    )


@router.post("/results/{result_id}/review")
def review_result(
    result_id: str,
    user: FormUser,
    db: DbDep,
    decision: Text = "",
    comment: Text = "",
    specialist: Text = "",
    back: Text = "",
) -> Response:
    queue = _back(back)
    try:
        result, new_run = reviews.decide(
            db, user, result_id, decision, comment, specialist=specialist == "yes"
        )
    except Invalid as exc:
        db.rollback()  # a decision that could not be carried out is not recorded
        url = f"{queue}&item={result_id}" if queue else f"/results/{result_id}#review"
        return redirect(url, str(exc), kind="bad")
    if new_run:
        db.commit()
        runs.submit(new_run.id)
        return redirect(f"/runs/{new_run.id}", "Re-evaluation started.")
    if queue:
        saved = f"Saved: {result.decision}. Showing the next answer in the queue."
        return redirect(queue, saved)
    return redirect(f"/results/{result_id}#review", "Your review was saved.")


def _back(value: str) -> str:
    """Return to the list a form came from. Only this app's own lists are accepted."""
    return value if value.startswith(("/review?", "/risk?")) else ""


@router.post("/flags/{flag_id}")
def verify_flag(
    flag_id: str, user: FormUser, db: DbDep, verdict: Text = "", back: Text = ""
) -> Response:
    flag = reviews.verify_flag(db, user, flag_id, verdict)
    done = "Flag set back to unverified." if verdict == "unverified" else f"Flag {verdict}."
    url = _back(back) or f"/results/{flag.result_id}#risk"
    if back in ("real", "sample"):
        url = f"/risk?data={back}"
    return redirect(url, done)


# --- Evaluation lab -----------------------------------------------------------------------

_LAB_DEFAULTS: dict[str, Any] = {
    "project_id": "",
    "name": "",
    "question": "",
    "response": "",
    "context": "",
    "reference": "",
    "model": "",
    "trace": "",
    "expected_tools": "",
    "forbidden_tools": "",
    "max_steps": "",
    "max_words": "",
    "min_words": "",
    "max_sentences": "",
    "must_include": "",
    "must_not_include": "",
    "instructions": "",
    "format": "",
    "json_schema": "",
    "evaluator": runs.LOCAL,
    "threshold": f"{DEFAULT_THRESHOLD}",
    "metrics": list(METRICS),
    "high_stakes": "",
}


def _lab(
    request: Request, user: User, db: DbDep, form: dict[str, Any], error: str = ""
) -> Response:
    return render(
        request,
        "evaluate.html",
        status_code=422 if error else 200,
        page="evaluate",
        form=_LAB_DEFAULTS | form,
        error=error,
        projects=projects.visible(db, user),
        targets=available_targets(),
        models_ready=all(lm.installed_status().values()),
    )


@router.get("/evaluate")
def lab_page(
    request: Request, user: UserDep, db: DbDep, case: str = "", message: str = "", result: str = ""
) -> Response:
    form: dict[str, Any] = {}
    if case:
        found = next(
            (
                c
                for p in projects.visible(db, user)
                for c in runs.cases(db, user, p.id)
                if c.id == case
            ),
            None,
        )
        if found is None:
            raise NotFound("Test case not found.")
        form = {
            "project_id": found.project_id,
            "name": found.name,
            "question": found.prompt,
            "context": found.context,
            "reference": found.reference,
            **_constraints_to_form(found.constraints),
        }
    elif message:
        form = _from_conversation(db, user, message)
    elif result:
        old = runs.get_result(db, user, result)
        form = {
            "project_id": old.run.project_id,
            "name": old.case_name or old.run.name,
            "question": old.prompt,
            "response": old.response,
            "context": "\n\n".join(p["text"] for p in old.passages),
            "reference": old.reference,
            "model": old.model,
            "trace": json.dumps(old.trace, indent=2) if old.trace else "",
            "metrics": old.run.config["metrics"],
            "threshold": f"{old.run.config['threshold']:g}",
            "high_stakes": next(
                (t["domain"] for t in old.high_stakes if t["basis"] == "declared"), ""
            ),
            **_constraints_to_form(old.constraints),
        }
    return _lab(request, user, db, form)


def _from_conversation(db: DbDep, user: User, value: str) -> dict[str, Any]:
    conversation_id, _, ordinal = value.partition(":")
    conversation = playground.get(db, user, conversation_id)
    index = _index(ordinal)
    if not 1 <= index < len(conversation.messages) or conversation.messages[index].error:
        raise NotFound("Message not found.")
    return {
        "project_id": conversation.project_id,
        "name": conversation.title,
        "question": conversation.messages[index - 1].content,
        "response": conversation.messages[index].content,
        "model": f"{conversation.provider}/{conversation.model}",
    }


ANY_ORDER = "(any order)"  # a line in the expected tools box that turns the order check off


def _tools_with_details(text: str) -> tuple[list[str], dict[str, Any]]:
    """Expected tools, one per line. Details that must be right can follow the name as JSON."""
    tools, details = [], {}
    for line in _lines(text):
        if line.lower() == ANY_ORDER:
            continue
        name, brace, rest = line.partition("{")
        name = name.strip()
        tools.append(name if brace else line)
        if brace:
            try:
                details[name] = json.loads(brace + rest)
            except ValueError:
                raise Invalid(
                    f"The details after {name or 'the tool name'} are not valid JSON. Example: "
                    'issue_refund {"order_id": "A-200"}'
                ) from None
    return tools, details


def _constraints_to_form(values: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    details, any_order = values.get("expected_arguments", {}), values.get("any_tool_order", False)
    if details or any_order:  # shown in the expected tools box, so that they are not lost
        tools = values.get("expected_tools", [])
        listed = [*tools, *(t for t in details if t not in tools)]
        shown = [f"{t} {json.dumps(details[t])}" if t in details else t for t in listed]
        hidden = ("expected_arguments", "any_tool_order")
        values = {k: v for k, v in values.items() if k not in hidden}
        values["expected_tools"] = [*([ANY_ORDER] if any_order else []), *shown]
    for key, value in values.items():
        if key == "json_schema":
            out[key] = json.dumps(value, indent=2)
        else:
            out[key] = "\n".join(value) if isinstance(value, list) else str(value)
    return out


def _form_to_constraints(form: dict[str, Any]) -> dict[str, Any]:
    schema = None
    if form["json_schema"].strip():
        try:
            schema = json.loads(form["json_schema"])
        except ValueError:
            raise Invalid("The JSON Schema is not valid JSON.") from None
        if not isinstance(schema, dict):
            raise Invalid("The JSON Schema must be a JSON object.")
    tools, details = _tools_with_details(form["expected_tools"])
    return runs.parse_constraints(
        {
            "max_words": _int(form["max_words"], "Maximum words"),
            "min_words": _int(form["min_words"], "Minimum words"),
            "max_sentences": _int(form["max_sentences"], "Maximum sentences"),
            "must_include": _lines(form["must_include"]),
            "must_not_include": _lines(form["must_not_include"]),
            "instructions": form["instructions"].strip(),
            "format": form["format"],
            "json_schema": schema,
            "expected_tools": tools,
            "expected_arguments": details,
            "any_tool_order": ANY_ORDER in form["expected_tools"].lower().splitlines(),
            "forbidden_tools": _lines(form["forbidden_tools"]),
            "max_steps": _int(form["max_steps"], "Maximum steps"),
        }
    )


@router.post("/evaluate")
def lab_submit(
    request: Request,
    user: FormUser,
    db: DbDep,
    project_id: Text = "",
    name: Text = "",
    question: Text = "",
    response: Text = "",
    context: Text = "",
    reference: Text = "",
    model: Text = "",
    trace: Text = "",
    expected_tools: Text = "",
    forbidden_tools: Text = "",
    max_steps: Text = "",
    max_words: Text = "",
    min_words: Text = "",
    max_sentences: Text = "",
    must_include: Text = "",
    must_not_include: Text = "",
    instructions: Text = "",
    format: Text = "",  # noqa: A002 - the form field name
    json_schema: Text = "",
    evaluator: Text = runs.LOCAL,
    threshold: Text = "0.7",
    metrics: Names = [],  # noqa: B006
    high_stakes: Text = "",
    action: Text = "evaluate",
) -> Response:
    form = {key: value for key, value in locals().items() if key in _LAB_DEFAULTS}
    try:
        limiter.hit(f"evaluate:{user.id}", get_settings().rate_limit_evaluate)
        rules = _form_to_constraints(form)
        title = name.strip() or " ".join(question.split())[:80]
        if action == "save_case":
            runs.save_case(
                db,
                user,
                project_id,
                name=title,
                prompt=question,
                context=context,
                reference=reference,
                constraints=rules,
            )
            return redirect("/test-cases", "Test case saved.")
        if not metrics:
            raise Invalid("Choose at least one metric.")
        config = runs.parse_config(
            {"metrics": metrics, "threshold": threshold, "evaluator": evaluator}
        )
        item = runs.Item(
            prompt=question,
            response=response,
            passages=runs.context_to_passages(context),
            reference=reference,
            constraints=rules,
            trace=runs.parse_steps(trace),
            case_name=title,
            model=model,
            high_stakes=[high_stakes] if high_stakes else [],
        )
        run = runs.create(
            db, user, project_id, name=title, kind="single", items=[item], config=config
        )
    except AppError as exc:
        db.rollback()
        return _lab(request, user, db, form, str(exc))
    db.commit()
    runs.submit(run.id)
    return redirect(f"/runs/{run.id}")


@router.get("/test-cases")
def test_cases(
    request: Request, user: UserDep, db: DbDep, project: str = "", q: str = ""
) -> Response:
    visible = projects.visible(db, user)
    chosen = [p for p in visible if not project or p.id == project]
    word = q.strip().lower()
    rows = [
        (p, [c for c in runs.cases(db, user, p.id) if word in f"{c.name}\n{c.prompt}".lower()])
        for p in chosen
    ]
    return render(
        request,
        "test_cases.html",
        page="test-cases",
        rows=rows,
        projects=visible,
        project=project,
        q=q,
        total=sum(len(c) for _, c in rows),
        describe=runs.describe_constraints,
    )


@router.post("/test-cases/{case_id}/delete")
def delete_case(case_id: str, user: FormUser, db: DbDep) -> Response:
    case = runs.delete_case(db, user, case_id)
    return redirect("/test-cases", f"Deleted “{case.name}”. Past results were kept.")


# --- Model comparison ---------------------------------------------------------------------


def _compare_page(
    request: Request, user: User, db: DbDep, error: str = "", **form: Any
) -> Response:
    usable = [p for p in projects.visible(db, user) if not p.is_sample]
    rows = [(p, runs.cases(db, user, p.id)) for p in usable]
    data = stats.resolve_data(db, user, form.pop("data", ""))
    chosen = form.pop("project", "")
    scope = stats.Filters(data, chosen)
    board = stats.dashboard(db, user, scope)
    # Charts stay readable with up to four sets. The table always lists every one.
    charted = sorted(board["models"], key=lambda m: -m["results"])[:4]
    charted.sort(key=lambda m: m["model"])  # so a colour does not depend on rank
    return render(
        request,
        "compare.html",
        status_code=422 if error else 200,
        page="compare",
        error=error,
        targets=available_targets(),
        providers=describe_providers(),
        rows=[(p, c) for p, c in rows if c],
        models=board["models"],
        charted=charted,
        columns=[(_short_model(m), m["quality"]) for m in charted],
        passing=[(_short_model(m), m["pass_rate"]) for m in charted],
        metrics=stats.metrics_by_model(db, user, scope),
        data=data,
        project=chosen,
        projects=[p for p in projects.visible(db, user) if p.is_sample == (data == "sample")],
        form=form,
    )


@router.get("/compare")
def compare_page(
    request: Request, user: UserDep, db: DbDep, data: str = "", project: str = ""
) -> Response:
    return _compare_page(request, user, db, data=data, project=project)


@router.post("/compare")
def compare_submit(
    request: Request,
    user: FormUser,
    db: DbDep,
    name: Text = "",
    targets: Names = [],  # noqa: B006
    cases: Names = [],  # noqa: B006
    evaluator: Text = runs.LOCAL,
    threshold: Text = "0.7",
) -> Response:
    try:
        limiter.hit(f"generate:{user.id}", get_settings().rate_limit_generate)
        if not targets:
            raise Invalid("Choose at least one model.")
        usable = [p for p in projects.visible(db, user) if not p.is_sample]
        chosen = [c for p in usable for c in runs.cases(db, user, p.id) if c.id in cases]
        if not chosen:
            raise Invalid("Choose at least one test case.")
        if len({c.project_id for c in chosen}) > 1:
            raise Invalid("Choose test cases from one project.")
        run = runs.create(
            db,
            user,
            chosen[0].project_id,
            name=name.strip() or "Model comparison",
            kind="comparison",
            items=runs.comparison_items(chosen, targets),
            config=runs.parse_config({"threshold": threshold, "evaluator": evaluator}),
        )
    except AppError as exc:
        db.rollback()
        return _compare_page(
            request, user, db, str(exc), name=name, targets=targets, cases=cases,
            evaluator=evaluator, threshold=threshold,
        )  # fmt: skip
    db.commit()
    runs.submit(run.id)
    return redirect(f"/runs/{run.id}")


# --- Knowledge base -----------------------------------------------------------------------


def _knowledge_page(
    request: Request, user: User, db: DbDep, project: str, error: str = "", **extra: Any
) -> Response:
    visible = projects.visible(db, user)
    chosen = next((p for p in visible if p.id == project), visible[0] if visible else None)
    return render(
        request,
        "knowledge.html",
        status_code=422 if error else 200,
        page="knowledge",
        projects=visible,
        project=chosen,
        documents=documents.listing(db, user, chosen.id) if chosen else [],
        error=error,
        targets=available_targets(),
        max_mb=get_settings().max_upload_mb,
        models_ready=lm.is_installed("embedder") and lm.is_installed("relevance"),
        **({"q": "", "k": 4, "passages": None, "answer": "", "reference": ""} | extra),
    )


@router.get("/knowledge")
def knowledge(
    request: Request, user: UserDep, db: DbDep, project: str = "", q: str = "", k: int = 4
) -> Response:
    if not q.strip():
        return _knowledge_page(request, user, db, project)
    if not project and (visible := projects.visible(db, user)):
        project = visible[0].id
    limiter.hit(f"evaluate:{user.id}", get_settings().rate_limit_evaluate)
    try:
        passages = documents.search(db, user, project, q, top_k=k)
    except (Invalid, lm.ModelUnavailable) as exc:
        return _knowledge_page(request, user, db, project, str(exc), q=q, k=k)
    return _knowledge_page(request, user, db, project, q=q, k=k, passages=passages)


@router.post("/knowledge/upload")
def upload(
    request: Request,
    user: FormUser,
    db: DbDep,
    file: Annotated[UploadFile | None, File()] = None,
    project_id: Text = "",
) -> Response:
    limiter.hit(f"upload:{user.id}", get_settings().rate_limit_upload)
    try:
        if file is None or not file.filename:
            raise Invalid("Choose a file to upload.")
        data = file.file.read(get_settings().max_upload_mb * 1_000_000 + 1)
        document = documents.add(db, user, project_id, file.filename, data)
    except (Invalid, lm.ModelUnavailable) as exc:
        db.rollback()
        return _knowledge_page(request, user, db, project_id, str(exc))
    count = len(document.chunks)
    message = f"Added “{document.filename}” as {count} passage{'s' if count != 1 else ''}."
    return redirect(f"/knowledge?project={document.project_id}", message)


@router.post("/knowledge/documents/{document_id}/delete")
def delete_document(document_id: str, user: FormUser, db: DbDep) -> Response:
    document = documents.remove(db, user, document_id)
    message = f"Deleted “{document.filename}”. Past evaluations keep their copied passages."
    return redirect(f"/knowledge?project={document.project_id}", message)


@router.post("/knowledge/evaluate")
def knowledge_evaluate(
    request: Request,
    user: FormUser,
    db: DbDep,
    project_id: Text = "",
    q: Text = "",
    k: Text = "4",
    source: Text = "paste",
    answer: Text = "",
    reference: Text = "",
) -> Response:
    """Retrieve again on the server, so that the passages scored are the ones really found."""
    passages = None
    top_k = _index(k, 4)
    try:
        limiter.hit(f"evaluate:{user.id}", get_settings().rate_limit_evaluate)
        passages = documents.search(db, user, project_id, q, top_k=top_k)
        provider, _, model = source.partition("/") if source != "paste" else ("", "", "")
        item = runs.Item(
            prompt=q,
            response=answer,
            passages=[
                {
                    "text": p.text,
                    "source": p.filename + (f", page {p.page}" if p.page else ""),
                    "similarity": p.similarity,
                }
                for p in passages
            ],
            reference=reference,
            provider=provider,
            model=model,
            generate=source != "paste",
            case_name=" ".join(q.split())[:80],
        )
        run = runs.create(
            db,
            user,
            project_id,
            name=f"RAG: {' '.join(q.split())[:80]}",
            kind="rag",
            items=[item],
            config=runs.RunConfig(),  # type: ignore[call-arg]
        )
    except (AppError, lm.ModelUnavailable) as exc:
        db.rollback()
        return _knowledge_page(
            request, user, db, project_id, str(exc), q=q, k=top_k, passages=passages,
            answer=answer, reference=reference,
        )  # fmt: skip
    db.commit()
    runs.submit(run.id)
    return redirect(f"/runs/{run.id}")


# --- Company brain ------------------------------------------------------------------------


def _brain_page(
    request: Request, user: User, db: DbDep, project: str, error: str = "", **extra: Any
) -> Response:
    visible = [p for p in projects.visible(db, user) if not p.is_sample]
    chosen = next((p for p in visible if p.id == project), visible[0] if visible else None)
    found = brain.facts(db, user, chosen.id) if chosen else []
    listed = brain.entities(found)
    wanted = cx.key(extra.pop("entity", ""))
    focus = next((e for e in listed if e.key == wanted), None)
    focus = focus or (listed[0] if listed else None)
    links = cx.connected(found, {focus.key}) if focus else []
    return render(
        request,
        "brain.html",
        status_code=422 if error else 200,
        page="brain",
        projects=visible,
        project=chosen,
        documents=documents.listing(db, user, chosen.id) if chosen else [],
        entities=listed,
        focus=focus,
        links=links,
        old=cx.outdated(found),
        fact_count=len(found),
        error=error,
        targets=[(p, label, m, stays_here(p)) for p, label, m in available_targets()],
        models_ready=all(lm.installed_status().values()),
        example=brain.EXAMPLE,
        example_exists=any(p.name == brain.EXAMPLE for p in visible),
        address=f"{str(request.base_url).rstrip('/')}/mcp",
        **({"question": "", "target": "", "answer": None} | extra),
    )


@router.get("/brain")
def brain_page(
    request: Request, user: UserDep, db: DbDep, project: str = "", entity: str = ""
) -> Response:
    return _brain_page(request, user, db, project, entity=entity)


@router.post("/brain/example")
def brain_example(request: Request, user: FormUser, db: DbDep) -> Response:
    try:
        project = brain.add_example(db, user)
    except (Invalid, lm.ModelUnavailable) as exc:
        db.rollback()
        return _brain_page(request, user, db, "", str(exc))
    return redirect(f"/brain?project={project.id}", "Added the example company.")


@router.post("/brain/map")
def brain_map(
    request: Request,
    user: FormUser,
    db: DbDep,
    project_id: Text = "",
    document_id: Text = "",
    target: Text = "",
) -> Response:
    try:
        db.commit()
        done = brain.map_document(user, document_id, target)
    except AppError as exc:
        return _brain_page(request, user, db, project_id, str(exc), target=target)
    message = f"Found {done.kept} connections in “{done.filename}”."
    if done.dropped:
        message += f" Left out {done.dropped} that the text did not back up."
    return redirect(f"/brain?project={done.project_id}", message)


@router.post("/brain/ask")
def brain_ask(
    request: Request,
    user: FormUser,
    db: DbDep,
    project_id: Text = "",
    question: Text = "",
    target: Text = "",
) -> Response:
    values = {"question": question, "target": target}
    try:
        db.commit()
        answer = brain.ask(user, project_id, question, target)
    except (AppError, lm.ModelUnavailable) as exc:
        return _brain_page(request, user, db, project_id, str(exc), **values)
    return _brain_page(request, user, db, project_id, answer=answer, **values)


@router.post("/brain/test")
def brain_test(
    request: Request, user: FormUser, db: DbDep, project_id: Text = "", target: Text = ""
) -> Response:
    try:
        db.commit()
        run_id = brain.test_connections(user, project_id, target)
    except (AppError, lm.ModelUnavailable) as exc:
        return _brain_page(request, user, db, project_id, str(exc), target=target)
    return redirect(f"/runs/{run_id}")


@router.post("/brain/connections/{fact_id}/delete")
def brain_remove(fact_id: str, user: FormUser, db: DbDep) -> Response:
    fact = brain.remove_fact(db, user, fact_id)
    return redirect(f"/brain?project={fact.project_id}", "Removed the connection.")


# --- Playground ---------------------------------------------------------------------------


def _playground(
    request: Request,
    user: User,
    db: DbDep,
    conversation: Any = None,
    error: str = "",
    draft: str = "",
) -> Response:
    return render(
        request,
        "playground.html",
        status_code=422 if error else 200,
        page="playground",
        conversation=conversation,
        evaluated=playground.evaluations(db, conversation) if conversation else {},
        recent=playground.recent(db, user),
        targets=available_targets(),
        providers=describe_providers(),
        projects=[p for p in projects.visible(db, user) if not p.is_sample],
        error=error,
        draft=draft,
    )


@router.get("/playground")
def playground_page(request: Request, user: UserDep, db: DbDep) -> Response:
    return _playground(request, user, db)


@router.get("/playground/{conversation_id}")
def conversation_page(request: Request, conversation_id: str, user: UserDep, db: DbDep) -> Response:
    return _playground(request, user, db, playground.get(db, user, conversation_id))


@router.post("/playground")
def playground_start(
    request: Request,
    user: FormUser,
    db: DbDep,
    project_id: Text = "",
    target: Text = "",
    system_prompt: Text = "",
    message: Text = "",
) -> Response:
    try:
        limiter.hit(f"generate:{user.id}", get_settings().rate_limit_generate)
        text = playground.validate_message(message)
        conversation = playground.start(db, user, project_id, target, system_prompt, text)
    except AppError as exc:
        db.rollback()
        return _playground(request, user, db, error=str(exc), draft=message)
    db.commit()
    playground.send(user, conversation.id, text)
    return redirect(f"/playground/{conversation.id}#latest")


@router.post("/playground/{conversation_id}")
def playground_send(
    request: Request, conversation_id: str, user: FormUser, db: DbDep, message: Text = ""
) -> Response:
    conversation = playground.get(db, user, conversation_id)
    try:
        limiter.hit(f"generate:{user.id}", get_settings().rate_limit_generate)
        db.commit()
        playground.send(user, conversation_id, message)
    except AppError as exc:
        return _playground(request, user, db, conversation, str(exc), message)
    return redirect(f"/playground/{conversation_id}#latest")


@router.post("/playground/{conversation_id}/evaluate")
def playground_evaluate(
    conversation_id: str, user: FormUser, db: DbDep, ordinal: Text = ""
) -> Response:
    """Score one stored answer with the default metrics."""
    conversation = playground.get(db, user, conversation_id)
    index = _index(ordinal)
    if not 1 <= index < len(conversation.messages) or conversation.messages[index].error:
        raise NotFound("Message not found.")
    limiter.hit(f"evaluate:{user.id}", get_settings().rate_limit_evaluate)
    answer = conversation.messages[index]
    item = runs.Item(
        prompt=conversation.messages[index - 1].content,
        response=answer.content,
        case_name=conversation.title,
        provider=conversation.provider,
        model=conversation.model,
        latency_ms=answer.latency_ms,
        input_tokens=answer.input_tokens,
        output_tokens=answer.output_tokens,
        cost_usd=answer.cost_usd,
    )
    run = runs.create(
        db,
        user,
        conversation.project_id,
        name=f"Playground: {conversation.title}"[:160],
        kind="single",
        items=[item],
        config=runs.RunConfig(),  # type: ignore[call-arg]
    )
    db.commit()
    runs.submit(run.id)
    return redirect(f"/runs/{run.id}")


# --- Risk, review, audit and reference ----------------------------------------------------


@router.get("/risk")
def risk_page(
    request: Request,
    user: UserDep,
    db: DbDep,
    data: str = "",
    project: str = "",
    severity: str = "",
    category: str = "",
    verification: str = "",
    p: Page = 1,
) -> Response:
    data = stats.resolve_data(db, user, data)
    found = stats.flags_page(
        db,
        user,
        data=data,
        project_id=project,
        severity=severity,
        category=category,
        verification=verification,
        page=p,
    )
    return render(
        request,
        "risk.html",
        page="risk",
        d=found,
        data=data,
        project=project,
        severity=severity,
        category=category,
        verification=verification,
        values={
            "data": data,
            "project": project,
            "severity": severity,
            "category": category,
            "verification": verification,
        },
        p=p,
        projects=[x for x in projects.visible(db, user) if x.is_sample == (data == "sample")],
    )


@router.get("/review")
def review_page(
    request: Request,
    user: UserDep,
    db: DbDep,
    status: str = "unreviewed",
    project: str = "",
    risk: str = "",
    need: str = "",
    q: str = "",
    item: str = "",
    p: Page = 1,
) -> Response:
    values = {"status": status, "project": project, "risk": risk, "need": need, "q": q, "p": p}
    status = "" if status == "all" else status
    rows, more = reviews.queue(
        db,
        user,
        status=status,
        project_id=project,
        risk=risk,
        held=need == "held",
        search=q,
        page=p,
    )
    chosen = runs.get_result(db, user, item) if item else rows[0] if rows else None
    return render(
        request,
        "review.html",
        page="review",
        rows=rows,
        r=chosen,
        more=more,
        p=p,
        status=status,
        project=project,
        risk=risk,
        need=need,
        q=q,
        values=values,
        counts=reviews.counts(db, user, project),
        projects=projects.visible(db, user),
        names={u.id: u.name for u in db.scalars(select(User))},
    )


@router.get("/audit")
def audit_page(
    request: Request,
    user: UserDep,
    db: DbDep,
    action: str = "",
    actor: str = "",
    start: str = "",
    end: str = "",
    p: Page = 1,
) -> Response:
    require(user, Role.ADMIN)
    rows, more = audit.search(
        db,
        action=action,
        actor=actor,
        start=_date(start),
        end=_date(end),
        limit=50,
        offset=(p - 1) * 50,
    )
    return render(
        request,
        "audit.html",
        page="audit",
        rows=rows,
        more=more,
        p=p,
        action=action,
        actor=actor,
        start=start,
        end=end,
        values={"action": action, "actor": actor, "start": start, "end": end},
        actions=audit.known_actions(db),
    )


@router.get("/methodology")
def methodology(request: Request, user: UserDep) -> Response:
    path = BASE_DIR / "benchmarks" / "results.json"
    measured = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
    return render(
        request,
        "methodology.html",
        page="methodology",
        measured=measured,
        specs=lm.SPECS,
        installed=lm.installed_status(),
    )


# --- Settings -----------------------------------------------------------------------------


@router.get("/settings")
def settings_page(request: Request, user: UserDep, db: DbDep) -> Response:
    return _settings(request, user, db)


def _settings(request: Request, user: User, db: DbDep, token: str = "") -> Response:
    admin = can(user, Role.ADMIN)
    tokens = select(ApiToken).where(ApiToken.user_id == user.id).order_by(ApiToken.created_at)
    visible = projects.visible(db, user)
    return render(
        request,
        "settings.html",
        page="settings",
        providers=describe_providers(),
        installed=lm.installed_status(),
        specs=lm.SPECS,
        tokens=list(db.scalars(tokens)),
        token=token,
        users=list(db.scalars(select(User).order_by(User.name))) if admin else [],
        rows=[(p, projects.members(db, p.id)) for p in visible],
        settings=get_settings(),
        mail_missing=mail.missing_settings(),
    )


@router.post("/settings/projects")
def add_project(user: FormUser, db: DbDep, name: Text = "", description: Text = "") -> Response:
    try:
        project = projects.create(db, user, name, description)
    except Invalid as exc:
        return redirect("/settings#projects", str(exc), kind="bad")
    return redirect("/settings#projects", f"Created project “{project.name}”.")


@router.post("/settings/projects/{project_id}/members")
def change_member(
    project_id: str, user: FormUser, db: DbDep, user_id: Text = "", action: Text = "add"
) -> Response:
    projects.set_member(db, user, project_id, user_id, member=action == "add")
    return redirect("/settings#projects", "Project access updated.")


@router.post("/settings/users")
def add_user(
    user: FormUser,
    db: DbDep,
    email: Text = "",
    name: Text = "",
    password: Text = "",
    role: Text = "",
) -> Response:
    require(user, Role.ADMIN)
    try:
        created = create_user(db, email=email, name=name, password=password, role=role)
    except Invalid as exc:
        return redirect("/settings#people", str(exc), kind="bad")
    audit.record(
        db,
        user,
        "user.created",
        entity="user",
        entity_id=created.id,
        email=created.email,
        role=role,
    )
    return redirect("/settings#people", f"Added {created.name}.")


@router.post("/settings/users/{user_id}")
def change_user(
    user_id: str, user: FormUser, db: DbDep, role: Text = "", active: Text = ""
) -> Response:
    require(user, Role.ADMIN)
    target = db.get(User, user_id)
    if target is None:
        raise NotFound("User not found.")
    if target.id == user.id:
        return redirect("/settings#people", "You cannot change your own access.", kind="bad")
    if role not in set(Role) or active not in ("yes", "no"):
        raise Invalid("Choose a valid role and status.")
    approved = target.pending and active == "yes"
    before = {"role": target.role, "active": target.active}
    target.role, target.active, target.pending = role, active == "yes", False
    if not target.active:
        end_all_sessions(db, target)
    audit.record(
        db, user, "user.changed", entity="user", entity_id=target.id, email=target.email,
        before=before, after={"role": role, "active": target.active},
    )  # fmt: skip
    if approved:
        message = f"Approved {target.name}. Give them access to a project next."
        return redirect("/settings#projects", message)
    return redirect("/settings#people", f"Updated {target.name}.")


@router.post("/settings/users/{user_id}/decline")
def decline_user(user_id: str, user: FormUser, db: DbDep) -> Response:
    name = signup.decline(db, user, user_id)
    return redirect("/settings#people", f"Declined the request from {name}.")


@router.post("/settings/password")
def change_password(
    request: Request, user: FormUser, db: DbDep, current: Text = "", password: Text = ""
) -> Response:
    limiter.hit(f"login:{_ip(request)}", get_settings().rate_limit_login)
    if authenticate(db, user.email, current) is None:
        return redirect("/settings#account", "The current password is not correct.", kind="bad")
    try:
        user.password_hash = hash_password(password, user.email)
    except Invalid as exc:
        return redirect("/settings#account", str(exc), kind="bad")
    end_all_sessions(db, user)
    password_reset.cancel_all(db, user)
    audit.record(db, user, "user.password_changed", entity="user", entity_id=user.id)
    return redirect("/login", "Password changed. Sign in again.")


@router.post("/settings/tokens")
def add_token(request: Request, user: FormUser, db: DbDep, name: Text = "") -> Response:
    try:
        record, token = issue_api_token(db, user, name)
    except Invalid as exc:
        return redirect("/settings#tokens", str(exc), kind="bad")
    audit.record(db, user, "api_token.created", entity="api_token", entity_id=record.id, name=name)
    # Shown in this response only. It is never put in a cookie or a URL.
    return _settings(request, user, db, token)


@router.post("/settings/tokens/{token_id}/delete")
def delete_token(token_id: str, user: FormUser, db: DbDep) -> Response:
    record = db.get(ApiToken, token_id)
    if record is None or record.user_id != user.id:
        raise NotFound("API token not found.")
    db.delete(record)
    audit.record(
        db, user, "api_token.revoked", entity="api_token", entity_id=record.id, name=record.name
    )
    return redirect("/settings#tokens", f"Revoked “{record.name}”.")

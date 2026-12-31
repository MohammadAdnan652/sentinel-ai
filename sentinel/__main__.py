"""Command line: `python -m sentinel <command>`."""

from __future__ import annotations

import argparse
import getpass
import os
import sys

from sentinel import __version__
from sentinel.config import get_settings
from sentinel.errors import AppError
from sentinel.logs import configure_logging


def _ask_password() -> str:
    password = getpass.getpass("Password (12 characters or more): ")
    if getpass.getpass("Repeat password: ") != password:
        raise SystemExit("The passwords do not match.")
    return password


def _create_admin(email: str, name: str) -> None:
    from sentinel.db.session import session_scope, upgrade_database
    from sentinel.security import create_user
    from sentinel.services import audit, projects

    upgrade_database()
    email = email or input("Email: ")
    name = name or input("Full name: ")
    password = os.environ.get("SENTINEL_ADMIN_PASSWORD", "") or _ask_password()
    with session_scope() as db:
        user = create_user(db, email=email, name=name, password=password, role="admin")
        audit.record(
            db,
            None,
            "user.created",
            entity="user",
            entity_id=user.id,
            email=user.email,
            role="admin",
        )
        projects.create(db, user, "My first project")
    print(f"Created administrator {email}.")


def _reset_password(email: str) -> None:
    """For when nobody can sign in and email is not set up. Needs access to the server."""
    from sqlalchemy import select

    from sentinel.db.models import User
    from sentinel.db.session import session_scope, upgrade_database
    from sentinel.security import end_all_sessions, hash_password
    from sentinel.services import audit, password_reset

    upgrade_database()
    email = (email or input("Email: ")).strip().lower()
    with session_scope() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            raise SystemExit("There is no account with that email.")
        user.password_hash = hash_password(_ask_password())
        password_reset.cancel_all(db, user)
        end_all_sessions(db, user)
        audit.record(db, None, "user.password_reset", entity="user", entity_id=user.id)
    print("Password changed. The account was signed out everywhere.")


def _seed_demo(reviews: bool) -> None:
    from sentinel.db.session import upgrade_database
    from sentinel.services.sample import seed

    upgrade_database()
    print("Evaluating the sample answers. This takes up to a minute.")
    seed(with_reviews=reviews)
    print("Sample project created. Choose “Sample data” on the dashboard.")


def _demo_setup() -> None:
    from sentinel.services import demo

    print("Preparing the public demo. Evaluating the sample answers takes up to a minute.")
    done = demo.prepare()
    if not done["sample"] and not done["example_company"]:
        print("The demo was already prepared.")
    else:
        print("Demo prepared. Start it with SENTINEL_DEMO_MODE=true python -m sentinel serve")


def _export_demo(out: str, base: str) -> None:
    from pathlib import Path

    from sentinel.services import static_demo

    done = static_demo.export(Path(out), base)
    print(f"Saved {done['pages']} pages to {out}, to be served at {base}")


def _benchmark() -> None:
    from sentinel.engine.benchmark import RESULTS, run

    results = run()
    for split in ("dev", "test"):
        claims, relevance = results["claims"][split], results["relevance"][split]
        print(f"\n{split}: {claims['total']} claims, accuracy {claims['accuracy']:.0%}")
        for name in ("supported", "contradicted", "problem"):
            r = claims[name]
            print(f"  {name:13} precision {r['precision']:.0%}  recall {r['recall']:.0%}")
        r = relevance["relevant"]
        print(
            f"  {'relevant':13} precision {r['precision']:.0%}  recall {r['recall']:.0%}  "
            f"({relevance['not_scored']} of {relevance['total']} not scored)"
        )
    print(f"\nSaved to {RESULTS}")


def _check_provider() -> None:
    """One small real call to each configured model. "Configured" alone proves nothing."""
    from sentinel.providers.base import ProviderError, Turn
    from sentinel.providers.registry import available_targets, get_provider

    if not (targets := available_targets()):
        raise SystemExit("No model is configured. Add a provider to .env first.")
    failed = False
    for provider, _, model in targets:
        try:
            reply = get_provider(provider).complete(
                model=model, turns=[Turn("user", "Reply with the single word: ready")]
            )
        except ProviderError as exc:
            failed = True
            print(f"FAILED  {provider}/{model}: {exc}")
        else:
            print(f"OK      {provider}/{model}: “{reply.text[:60]}” in {reply.latency_ms} ms")
    if failed:
        raise SystemExit(1)


def _serve(host: str, port: int) -> None:
    import uvicorn

    from sentinel.web.app import create_app

    # One process: the rate limiter and the run queue live in memory.
    # The app logs requests itself. Uvicorn's access log would add query strings, which can hold
    # what people searched for.
    uvicorn.run(
        create_app(), host=host, port=port, log_config=None, access_log=False, server_header=False
    )


def main() -> None:
    parser = argparse.ArgumentParser(prog="sentinel", description=f"SENTINEL AI {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="start the web application")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    commands.add_parser("download-models", help="download the local evaluation models (220 MB)")
    admin = commands.add_parser("create-admin", help="create an administrator account")
    admin.add_argument("--email", default="")
    admin.add_argument("--name", default="")
    reset = commands.add_parser("reset-password", help="set a new password for an account")
    reset.add_argument("--email", default="")
    demo = commands.add_parser("seed-demo", help="add the synthetic customer-support project")
    demo.add_argument("--no-reviews", action="store_true", help="leave out the scripted reviews")
    commands.add_parser("demo-setup", help="prepare the public read-only demo")
    export = commands.add_parser("export-demo", help="save the demo as a static website")
    export.add_argument("--out", default="site")
    export.add_argument("--base", default="/", help="where the site is served, e.g. /sentinel-ai/")
    commands.add_parser("benchmark", help="measure the local evaluator on labelled examples")
    commands.add_parser("check-provider", help="make one real call to each configured model")
    args = parser.parse_args()
    configure_logging(get_settings())
    try:
        if args.command == "serve":
            _serve(args.host, args.port)
        elif args.command == "download-models":
            from sentinel.engine.local_models import download_all

            download_all()
        elif args.command == "create-admin":
            _create_admin(args.email, args.name)
        elif args.command == "reset-password":
            _reset_password(args.email)
        elif args.command == "seed-demo":
            _seed_demo(not args.no_reviews)
        elif args.command == "demo-setup":
            _demo_setup()
        elif args.command == "export-demo":
            _export_demo(args.out, args.base)
        elif args.command == "check-provider":
            _check_provider()
        elif args.command == "benchmark":
            _benchmark()
    except AppError as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()

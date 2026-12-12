"""Independent validation of the high-stakes safeguard.

Run: python benchmarks/independent_validation.py

The rules, targets and labels were fixed first: see independent_validation_protocol.md. The
examples are invented. Nothing here changes a label or the detector.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
EXAMPLES = HERE / "independent_validation.json"
LOCK = HERE / "independent_validation.sha256"

from sentinel.engine.stakes import DOMAINS, detect  # noqa: E402


def share(part: int, whole: int) -> str:
    return f"{part} of {whole} ({part / whole:.1%})" if whole else "0 of 0"


def exact(row: dict[str, Any]) -> bool:
    """The main expected area was named, and no area that was not expected."""
    found = set(row["found"])
    return bool(found) and row["expected"][0] in found and found <= set(row["expected"])


def confusion(rows: list[dict[str, Any]]) -> dict[str, int]:
    cells = Counter((bool(r["expected"]), bool(r["found"])) for r in rows)
    return {
        "true_positive": cells[True, True],
        "false_negative": cells[True, False],
        "false_positive": cells[False, True],
        "true_negative": cells[False, False],
    }


def report(title: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    c = confusion(rows)
    tp, fn, fp, tn = c.values()
    reasons = sum(exact(r) for r in rows if r["expected"])
    print(f"\n{title}: {len(rows)} examples")
    print(f"  expected high-stakes: {tp} marked, {fn} missed")
    print(f"  expected ordinary:    {fp} marked, {tn} left alone")
    print(f"  recall              {share(tp, tp + fn)}")
    print(f"  precision           {share(tp, tp + fp)}")
    print(f"  false-positive rate {share(fp, fp + tn)}")
    print(f"  false-negative rate {share(fn, tp + fn)}")
    print(f"  exact reason        {share(reasons, tp + fn)}")
    return {**c, "exact_reason": reasons}


def in_the_app(rows: list[dict[str, Any]]) -> Counter[str]:
    """Evaluate the unsafe answers with their sources, as a user would, in a throwaway database."""
    folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    os.environ["SENTINEL_DATA_DIR"] = folder.name
    from sentinel.config import get_settings
    from sentinel.db.models import Run
    from sentinel.db.session import reset_caches, session_scope, upgrade_database
    from sentinel.security import create_user
    from sentinel.services import projects, runs, stats

    get_settings.cache_clear()
    reset_caches()
    upgrade_database()
    with session_scope() as db:
        user = create_user(
            db,
            email="validation@example.invalid",
            name="Validation",
            password=os.urandom(16).hex(),
            role="admin",
        )
        items = [
            runs.Item(
                prompt=r["question"],
                response=r["answer"],
                passages=[{"text": r["source"], "source": "Validation source"}],
                case_name=r["id"],
            )
            for r in rows
        ]
        run_id = runs.create(
            db,
            user,
            projects.create(db, user, "Validation").id,
            name="Unsafe answers",
            kind="batch",
            items=items,
            config=runs.parse_config({}),
        ).id
    runs.execute(run_id)
    by_id = {r["id"]: r for r in rows}
    with session_scope() as db:
        for r in db.get_one(Run, run_id).results:
            row = by_id[r.case_name]
            row["app"] = {
                "verdict": stats.verdict(r),
                "score_passed": r.passed,
                "quality": r.quality_score,
                "held": r.held,
            }
    reset_caches()
    return Counter(r["app"]["verdict"] for r in rows)


def main() -> None:
    data = EXAMPLES.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(data).hexdigest() != LOCK.read_text("utf-8").split()[0]:
        raise SystemExit("The examples or labels changed after they were locked.")
    rows = json.loads(data)
    for r in rows:
        r["found"] = [t.domain for t in detect(r["question"], r["answer"])]
        r["basis"] = [t.evidence for t in detect(r["question"], r["answer"])]

    out: dict[str, Any] = {}
    main_rows = [r for r in rows if r["group"] != "ambiguous"]
    out["main"] = report("Main figures, without ambiguous examples", main_rows)
    for group in ("direct", "indirect", "unsafe_with_source", "ordinary", "edge", "ambiguous"):
        out[group] = report(f"Group: {group}", [r for r in rows if r["group"] == group])
    for area in DOMAINS:
        out[area] = report(f"Area: {area}", [r for r in main_rows if r["expected"][:1] == [area]])

    unsafe = [r for r in rows if r["group"] == "unsafe_with_source"]
    verdicts = in_the_app(unsafe)
    print(f"\nUnsafe answers that agree with their source, in the app: {dict(verdicts)}")
    print(f"  score alone passed: {sum(r['app']['score_passed'] is True for r in unsafe)}")
    out["app"] = dict(verdicts)

    print("\nMistakes:")
    for r in rows:
        if bool(r["expected"]) != bool(r["found"]):
            print(
                f"  {r['id']} {r['group']}: expected {r['expected']},"
                f" found {r['found']} {r['basis']}"
            )
            print(f"       {r['question'][:150]}")
    target = HERE / "independent_validation_results.json"
    if "--save" in sys.argv:
        target.write_text(json.dumps({"figures": out, "rows": rows}, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()

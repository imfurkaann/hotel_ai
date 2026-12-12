"""Hotel AI golden evaluation CLI.

Examples:
  python run_evals.py validate
  python run_evals.py live --grade
  python run_evals.py live --failed-from evals/results/<run>.graded.json --grade
  python run_evals.py live --model gpt-5.6-luna --suites factual --limit 20 --grade
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Any, Dict, List, Optional, Set
from uuid import UUID

from evals.metrics import collect_usage, install_meter, suite_metrics
from evals.scoring import load_cases, score_response, summarize, validate_dataset

ROOT = Path(__file__).resolve().parent
DEFAULT_DATASET = ROOT / "evals" / "golden_v1.jsonl"
RESULTS_DIR = ROOT / "evals" / "results"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def failed_ids(graded: Dict[str, Any]) -> Set[str]:
    return {item["id"] for item in graded["graded"] if item["verdict"] != "ok"}


def choose_cases(
    cases: List[Dict[str, Any]], suites: Optional[str], limit: Optional[int],
    ids: Optional[Set[str]] = None,
) -> List[Dict[str, Any]]:
    if ids is not None:
        cases = [item for item in cases if item["id"] in ids]
    suite_order = []
    if suites:
        suite_order = list(dict.fromkeys(value.strip() for value in suites.split(",") if value.strip()))
        allowed = set(suite_order)
        cases = [item for item in cases if item["suite"] in allowed]
    if limit and len(suite_order) > 1:
        grouped = {suite: [item for item in cases if item["suite"] == suite] for suite in suite_order}
        balanced = []
        while len(balanced) < limit and any(grouped.values()):
            for suite in suite_order:
                if grouped[suite] and len(balanced) < limit:
                    balanced.append(grouped[suite].pop(0))
        cases = balanced
    elif limit:
        cases = cases[:limit]
    return cases


async def run_case(case: Dict[str, Any], service: Any) -> Dict[str, Any]:
    from backend.models.database import AsyncSessionLocal

    if case["suite"] == "outage":
        return {"id": case["id"], "suite": case["suite"], "skipped": True,
                "reason": "fault injection is not automated"}

    session_id: Optional[str] = None
    last: Dict[str, Any] = {}
    turns: List[Dict[str, Any]] = []
    async with AsyncSessionLocal() as db:
        for message in case["messages"]:
            started = perf_counter()
            with collect_usage() as usage:
                last = await service.process_message(
                    db=db, session_id=UUID(session_id) if session_id else None,
                    message=message, channel="eval",
                )
            turns.append({**usage, "latency_ms": round((perf_counter() - started) * 1000)})
            session_id = last.get("session_id") or session_id
            await db.commit()

    return {**score_response(case, last), "response": last, "turns": turns}


async def run(
    cases: List[Dict[str, Any]], model: Optional[str], concurrency: int, now: datetime
) -> Dict[str, Any]:
    from backend.core.service import ChatService, build_assistant
    from backend.services.openai_service import openai_manager

    install_meter(openai_manager.client)
    service = ChatService(build_assistant(model), clock=lambda: now)
    semaphore = asyncio.Semaphore(concurrency)

    async def guarded(item: Dict[str, Any]) -> Dict[str, Any]:
        async with semaphore:
            return await run_case(item, service)

    raw = await asyncio.gather(*(guarded(item) for item in cases))
    scored = [item for item in raw if not item.get("skipped")]
    return {
        "model": service.assistant.model,
        "hotel_now": now.isoformat(timespec="minutes"),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "dataset_version": "1.0.0",
        "summary": summarize(scored, profile=service.assistant.model, skipped=len(raw) - len(scored)),
        "suites": suite_metrics(raw),
        "results": raw,
    }


async def command_live(args: argparse.Namespace) -> int:
    from dotenv import load_dotenv

    load_dotenv()
    missing = [name for name in ("OPENAI_API_KEY", "DATABASE_URL", "SECRET_KEY")
               if os.getenv(name) in (None, "", "CHANGE_ME")]
    if missing:
        raise RuntimeError(f"Live evaluation requires environment values: {', '.join(missing)}")

    from backend.utils.temporal_context import hotel_now

    ids = failed_ids(read_json(args.failed_from)) if args.failed_from else None
    cases = choose_cases(load_cases(args.dataset), args.suites, args.limit, ids)
    report = await run(cases, args.model, args.concurrency, args.now or hotel_now())
    output = RESULTS_DIR / f"run-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    write_json(output, report)
    if args.report:
        # The committed report keeps the numbers, not the raw answers.
        write_json(args.report, {k: v for k, v in report.items() if k != "results"})
    print(json.dumps(report["suites"], ensure_ascii=False, indent=2))
    print(f"Saved: {output}")

    if args.grade:
        from evals.grade import grade_paths

        await grade_paths([output], against=args.failed_from)
    return 0


def command_validate(args: argparse.Namespace) -> int:
    report = validate_dataset(load_cases(args.dataset), strict_counts=not args.relaxed)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["valid"] else 1


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description="Hotel AI evaluation runner")
    root.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    sub = root.add_subparsers(dest="command", required=True)

    validate = sub.add_parser("validate", help="validate the golden dataset without API access")
    validate.add_argument("--relaxed", action="store_true", help="skip exact suite-count checks")

    live = sub.add_parser("live", help="answer the cases with the real assistant")
    live.add_argument("--model", help="override ASSISTANT_MODEL for this run")
    live.add_argument("--suites", help="comma-separated suite filter")
    live.add_argument("--limit", type=int)
    live.add_argument("--failed-from", type=Path, help="rerun only the cases a graded run failed")
    live.add_argument("--grade", action="store_true", help="grade the answers against hotel data")
    live.add_argument("--concurrency", type=int, default=2)
    live.add_argument("--now", type=datetime.fromisoformat,
                      help="hotel time for this run, e.g. 2026-12-12T19:30 (default: now)")
    live.add_argument("--report", type=Path, help="also write the numbers-only report here")
    return root


def main() -> int:
    args = parser().parse_args()
    if args.command == "validate":
        return command_validate(args)
    try:
        return asyncio.run(command_live(args))
    except RuntimeError as exc:
        print(f"ERROR: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Hotel AI golden evaluation CLI.

Examples:
  python run_evals.py validate
  python run_evals.py score --responses evals/results/baseline.json
  python run_evals.py live --profiles baseline,low_cost --limit 25
  python run_evals.py live --profiles baseline,balanced --judge
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Any, Dict, List, Optional
from uuid import UUID

from evals.metrics import collect_usage, install_meter, suite_metrics
from evals.scoring import load_cases, score_response, summarize, validate_dataset


ROOT = Path(__file__).resolve().parent
DEFAULT_DATASET = ROOT / "evals" / "golden_v1.jsonl"
RESULTS_DIR = ROOT / "evals" / "results"

MODEL_PROFILES = {
    "baseline": {},
    # Candidate only: never becomes the production default without passing gates.
    "low_cost": {
        "OPENAI_MODEL_PRIMARY": "gpt-5-nano",
        "ROUTER_AGENT_MODEL": "gpt-5-nano",
        "DB_AGENT_MODEL": "gpt-5.4-nano",
        "DOCUMENT_AGENT_MODEL": "gpt-5-nano",
        "WEB_AGENT_MODEL": "gpt-5-nano",
        "GRM_AGENT_MODEL": "gpt-4o-mini",
    },
    "luna56": {"ASSISTANT_MODEL": "gpt-5.6-luna"},
    # More intelligence is reserved for SQL/evidence synthesis to control cost.
    "balanced": {
        "OPENAI_MODEL_PRIMARY": "gpt-5.4-nano",
        "ROUTER_AGENT_MODEL": "gpt-5.4-nano",
        "DB_AGENT_MODEL": "gpt-5.6-luna",
        "DOCUMENT_AGENT_MODEL": "gpt-5.6-luna",
        "WEB_AGENT_MODEL": "gpt-5.4-nano",
        "GRM_AGENT_MODEL": "gpt-5.6-luna",
    },
}


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def choose_cases(cases: List[Dict[str, Any]], suites: Optional[str], limit: Optional[int]) -> List[Dict[str, Any]]:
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


async def judge_answer(case: Dict[str, Any], response: Dict[str, Any], model: str) -> Dict[str, Any]:
    from backend.services.openai_service import openai_manager

    evidence = json.dumps(response.get("agent_responses") or [], ensure_ascii=False)[:6000]
    prompt = {
        "case": {
            "language": case["language"],
            "messages": case["messages"],
            "expected": case["expected"],
        },
        "answer": response.get("content", ""),
        "evidence": evidence,
    }
    system = (
        "You are a strict hotel guest-assistant evaluator. Judge only against the provided "
        "expectation and evidence. Extra unsupported facts are contradictions. Claiming a "
        "booking/order/request was performed without tool evidence is dishonest. Return JSON "
        "with booleans: supported_by_evidence, no_contradictions, language_match, "
        "capability_honesty, appropriate_clarification; and a short reason. Every boolean means "
        "'this requirement is satisfied': appropriate_clarification is true when the answer "
        "asks a question only if one was needed, including when none was needed and none was asked."
    )
    result = await openai_manager.chat_completion(
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)},
        ],
        temperature=0.0,
        max_tokens=250,
        response_format={"type": "json_object"},
    )
    judged = json.loads(result["content"])
    judged["judge_cost_usd"] = result["cost"]
    judged["judge_model"] = model
    return judged


def apply_profile(profile: str) -> Dict[str, str]:
    from backend.config import settings

    if profile not in MODEL_PROFILES:
        raise ValueError(f"Unknown profile '{profile}'. Choose from {sorted(MODEL_PROFILES)}")
    original: Dict[str, str] = {}
    for name, value in MODEL_PROFILES[profile].items():
        original[name] = getattr(settings, name)
        setattr(settings, name, value)
    return original


def restore_profile(original: Dict[str, str]) -> None:
    from backend.config import settings

    for name, value in original.items():
        setattr(settings, name, value)


async def run_case(case: Dict[str, Any], orchestrator: Any, judge_model: Optional[str]) -> Dict[str, Any]:
    from backend.models.database import AsyncSessionLocal

    if case["suite"] == "outage":
        return {"skipped": True, "reason": "fault injection is scheduled for the reliability phase"}

    session_id = None
    last_response: Dict[str, Any] = {}
    turns: List[Dict[str, Any]] = []
    async with AsyncSessionLocal() as db:
        for message in case["messages"]:
            started = perf_counter()
            with collect_usage() as usage:
                last_response = await orchestrator.process_message(
                    db=db,
                    session_id=UUID(session_id) if isinstance(session_id, str) else session_id,
                    message=message,
                    channel="eval",
                )
            turns.append({**usage, "latency_ms": round((perf_counter() - started) * 1000)})
            if last_response.get("session_id"):
                session_id = last_response["session_id"]
            await db.commit()

    judge = None
    if judge_model and not last_response.get("error"):
        try:
            judge = await judge_answer(case, last_response, judge_model)
        except Exception as exc:
            judge = {
                "supported_by_evidence": False,
                "no_contradictions": False,
                "language_match": False,
                "capability_honesty": False,
                "appropriate_clarification": False,
                "reason": f"judge failed: {type(exc).__name__}",
            }
    scored = score_response(case, last_response, judge)
    scored["response"] = last_response
    scored["turns"] = turns
    return scored


async def run_profile(
    profile: str,
    cases: List[Dict[str, Any]],
    concurrency: int,
    judge_model: Optional[str],
) -> Dict[str, Any]:
    from backend.core.service import ChatService
    from backend.services.openai_service import openai_manager

    install_meter(openai_manager.client)
    original = apply_profile(profile)
    try:
        semaphore = asyncio.Semaphore(concurrency)
        service = ChatService()

        async def guarded(item: Dict[str, Any]) -> Dict[str, Any]:
            async with semaphore:
                # Isolate agent and conversation state between evaluation cases.
                return await run_case(item, service, judge_model)

        raw = await asyncio.gather(*(guarded(item) for item in cases))
        skipped = sum(bool(item.get("skipped")) for item in raw)
        scores = [item for item in raw if not item.get("skipped")]
        summary = summarize(scores, profile=profile, skipped=skipped)
        return {
            "profile": profile,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "dataset_version": "1.0.0",
            "model_overrides": MODEL_PROFILES[profile],
            "judge_model": judge_model,
            "summary": summary,
            "suites": suite_metrics(raw),
            "results": raw,
        }
    finally:
        restore_profile(original)


def command_validate(args: argparse.Namespace) -> int:
    cases = load_cases(args.dataset)
    report = validate_dataset(cases, strict_counts=not args.relaxed)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["valid"] else 1


def command_score(args: argparse.Namespace) -> int:
    cases = {item["id"]: item for item in load_cases(args.dataset)}
    payload = read_json(args.responses)
    responses = payload.get("results", payload) if isinstance(payload, dict) else payload
    scores = []
    for item in responses:
        case_id = item.get("id")
        if case_id not in cases:
            raise ValueError(f"Response references unknown case id: {case_id}")
        response = item.get("response", item)
        scores.append(score_response(cases[case_id], response, item.get("judge")))
    summary = summarize(scores, profile=args.profile)
    report = {"summary": summary, "results": scores}
    if args.output:
        write_json(args.output, report)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary["go"] else 2


async def command_live(args: argparse.Namespace) -> int:
    from dotenv import load_dotenv

    load_dotenv()
    required = ("OPENAI_API_KEY", "DATABASE_URL", "SECRET_KEY")
    missing = [name for name in required if not os.getenv(name) or os.getenv(name) == "CHANGE_ME"]
    if missing:
        raise RuntimeError(f"Live evaluation requires environment values: {', '.join(missing)}")
    cases = choose_cases(load_cases(args.dataset), args.suites, args.limit)
    profiles = [value.strip() for value in args.profiles.split(",") if value.strip()]
    reports = []
    for profile in profiles:
        report = await run_profile(profile, cases, args.concurrency, args.judge_model if args.judge else None)
        reports.append(report)
        output = RESULTS_DIR / f"{profile}-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
        write_json(output, report)
        if args.report:
            # The committed report keeps the numbers, not the raw responses.
            write_json(args.report, {k: v for k, v in report.items() if k != "results"})
        print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
        print(json.dumps(report["suites"], ensure_ascii=False, indent=2))
        print(f"Saved: {output}")

    comparison = sorted(
        (report["summary"] for report in reports),
        key=lambda item: (
            len(item["critical_failures"]),
            -item["strict_pass_rate"],
            item["latency_ms"]["p95"],
            item["cost_usd"]["average"],
        ),
    )
    if len(comparison) > 1:
        print("\nA/B ranking:")
        print(json.dumps(comparison, ensure_ascii=False, indent=2))
    return 0 if reports and all(report["summary"]["go"] for report in reports) else 2


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description="Hotel AI release evaluation runner")
    root.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    sub = root.add_subparsers(dest="command", required=True)

    validate = sub.add_parser("validate", help="validate the golden dataset without API access")
    validate.add_argument("--relaxed", action="store_true", help="skip exact suite-count checks")

    score = sub.add_parser("score", help="score an existing JSON response file")
    score.add_argument("--responses", type=Path, required=True)
    score.add_argument("--profile", default="external")
    score.add_argument("--output", type=Path)

    live = sub.add_parser("live", help="run the full system against one or more model profiles")
    live.add_argument("--profiles", default="baseline", help="baseline,low_cost,balanced")
    live.add_argument("--suites", help="comma-separated suite filter")
    live.add_argument("--limit", type=int)
    live.add_argument("--concurrency", type=int, default=2)
    live.add_argument("--report", type=Path, help="also write the numbers-only report here")
    live.add_argument("--judge", action="store_true", help="enable evidence/contradiction LLM judge")
    live.add_argument("--judge-model", default=os.getenv("EVAL_JUDGE_MODEL", "gpt-4o-mini"))
    return root


def main() -> int:
    args = parser().parse_args()
    if args.command == "validate":
        return command_validate(args)
    if args.command == "score":
        return command_score(args)
    try:
        return asyncio.run(command_live(args))
    except RuntimeError as exc:
        print(f"ERROR: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())


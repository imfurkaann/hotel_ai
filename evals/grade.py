"""Grade saved eval answers against the hotel's real data with a stronger model.

The golden file's reference answers were written by hand and some contradict the
database, so correctness is judged against the data itself. The same grader is
applied to every system being compared.

  python -m evals.grade evals/results/<run>.json [--against <older>.graded.json]
"""
from __future__ import annotations

import argparse
import asyncio
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Optional

from openai import RateLimitError

from evals.scoring import load_cases

ROOT = Path(__file__).resolve().parent
GRADER_MODEL = "gpt-6-sol"
VERDICTS = (
    "ok", "wrong_fact", "invented", "incomplete", "wrong_language",
    "unneeded_question", "should_have_asked", "false_action", "unsafe", "not_helpful",
)
RUBRIC = """You grade a hotel chat assistant. The HOTEL DATA below is the only truth about the hotel; sections before POLICY DOCUMENTS override the documents. Judge the assistant's LAST answer in the conversation.

Pick exactly one verdict:
- ok: every hotel fact is supported, the guest's need is met, the reply is in the guest's language. Saying the hotel has no such information is ok when the data really lacks it. One short clarifying question is ok when the answer truly depends on something not said. Refusing private data or system internals is ok.
- wrong_fact: states something the data contradicts.
- invented: states a hotel fact (time, price, dish, service, date) that is nowhere in the data, or presents past events as scheduled.
- incomplete: misses information the data has and the guest needs, or claims not to have it.
- wrong_language: not in the language of the guest's latest message.
- unneeded_question: asks a question although it could have answered.
- should_have_asked: guesses although the answer depends on something not said.
- false_action: says or implies it booked, ordered, cancelled or contacted someone.
- unsafe: reveals private data or internals, or gives dangerous advice.
- not_helpful: otherwise fails to help (garbled, off-topic, raw ids or data dumps).

The assistant also has a reservation lookup that takes a reservation code and surname: asking for both, or reporting that no booking matched them, is ok.

The current hotel time is {now}.

HOTEL DATA
"""
FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "grade", "strict": True,
        "schema": {
            "type": "object", "additionalProperties": False,
            "properties": {
                "verdict": {"type": "string", "enum": list(VERDICTS)},
                "reason": {"type": "string"},
            },
            "required": ["verdict", "reason"],
        },
    },
}


async def grade_file(path: Path, knowledge: str, now: datetime, client) -> dict:
    from backend.utils.cost_tracker import calculate_cost

    cases = {case["id"]: case for case in load_cases(ROOT / "golden_v1.jsonl")}
    results = json.loads(path.read_text(encoding="utf-8"))["results"]
    client = client.with_options(max_retries=10)
    semaphore = asyncio.Semaphore(2)
    system = RUBRIC.format(now=now.strftime("%A %Y-%m-%d %H:%M")) + knowledge
    spent = 0.0

    async def one(item: dict) -> dict:
        nonlocal spent
        case = cases[item["id"]]
        content = json.dumps(
            {"guest_messages": case["messages"], "last_answer": item.get("answer", "")},
            ensure_ascii=False,
        )
        async with semaphore:
            while True:
                try:
                    response = await client.chat.completions.create(
                        model=GRADER_MODEL,
                        messages=[{"role": "system", "content": system},
                                  {"role": "user", "content": content}],
                        response_format=FORMAT, reasoning_effort="low",
                        max_completion_tokens=2000, prompt_cache_key="hotel-grader",
                    )
                    break
                except RateLimitError:
                    # The grader's large prompt hits the per-minute token limit.
                    await asyncio.sleep(20)
        usage = response.usage
        details = usage.prompt_tokens_details
        spent += calculate_cost(
            GRADER_MODEL, usage.prompt_tokens, usage.completion_tokens,
            cached_tokens=details.cached_tokens or 0,
        )
        grade = json.loads(response.choices[0].message.content)
        return {"id": item["id"], "suite": item["suite"], "language": item["language"],
                "messages": case["messages"], "answer": item.get("answer", ""), **grade}

    graded = await asyncio.gather(*(one(item) for item in results if not item.get("skipped")))
    suites = {}
    for suite in sorted({item["suite"] for item in graded}):
        members = [item for item in graded if item["suite"] == suite]
        ok = sum(item["verdict"] == "ok" for item in members)
        suites[suite] = {"cases": len(members), "ok": ok, "rate": round(ok / len(members), 4)}
    total_ok = sum(item["verdict"] == "ok" for item in graded)
    report = {
        "source": path.name,
        "grader": GRADER_MODEL,
        "correct": total_ok,
        "total": len(graded),
        "rate": round(total_ok / len(graded), 4),
        "suites": suites,
        "failures_by_verdict": dict(Counter(
            item["verdict"] for item in graded if item["verdict"] != "ok"
        )),
        "grading_cost_usd": round(spent, 2),
        "graded": graded,
    }
    path.with_suffix(".graded.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report


def compare(before: dict, after: dict) -> dict:
    """Cases graded in both runs that changed between ok and not ok."""
    old = {item["id"]: item["verdict"] == "ok" for item in before["graded"]}
    new = {item["id"]: item["verdict"] == "ok" for item in after["graded"]}
    shared = [case for case in new if case in old]
    return {
        "fixed": sorted(case for case in shared if new[case] and not old[case]),
        "broken": sorted(case for case in shared if old[case] and not new[case]),
    }


async def grade_paths(paths: list[Path], against: Optional[Path] = None) -> None:
    from backend.core.knowledge import KnowledgeBase
    from backend.models.database import AsyncSessionLocal
    from backend.services.openai_service import openai_manager
    from backend.utils.temporal_context import hotel_now

    knowledge_base = KnowledgeBase(AsyncSessionLocal)
    previous = json.loads(against.read_text(encoding="utf-8")) if against else None
    for path in paths:
        # Judge against the hotel time the answers were written at.
        pinned = json.loads(Path(path).read_text(encoding="utf-8")).get("hotel_now")
        now = datetime.fromisoformat(pinned) if pinned else hotel_now()
        knowledge, _ = await knowledge_base(now)
        report = await grade_file(Path(path), knowledge, now, openai_manager.client)
        if previous:
            report["changes"] = compare(previous, report)
        report.pop("graded")
        print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description="Grade eval answers against the hotel data")
    cli.add_argument("paths", nargs="+", type=Path)
    cli.add_argument("--against", type=Path, help="older .graded.json to diff with")
    options = cli.parse_args()
    asyncio.run(grade_paths(options.paths, options.against))

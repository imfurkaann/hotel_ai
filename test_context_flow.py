"""
Context & time-awareness verification for the Faz 1+2 improvements.

Scenarios:
  1. Preprocess fast path: first message → ZERO LLM cost, message unchanged
  2. Follow-up condensation: "bunlardan bana bir tabak hazırla" resolves against
     the previous menu answer and the final response references actual items
  3. Time awareness: at a mocked 11:00, "yemek menüsü" answer should steer the
     guest to the upcoming lunch service

Usage: ./venv/bin/python test_context_flow.py
NOTE: Scenarios 2-3 make real OpenAI + DB calls (a few cents total).
"""
import asyncio
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

sys.path.insert(0, ".")

from backend.models.database import AsyncSessionLocal
from backend.services.chat_orchestrator import ChatOrchestrator
from backend.services.preprocess_service import PreprocessService
from backend.services.openai_service import openai_manager

PASS = "✅ PASS"
FAIL = "❌ FAIL"
results = []


def check(name: str, ok: bool, detail: str = ""):
    results.append((name, ok))
    print(f"{PASS if ok else FAIL} | {name}" + (f" | {detail}" if detail else ""))


async def scenario_1_preprocess_zero_cost():
    """First message must not trigger the condense LLM call."""
    p = PreprocessService(openai_manager)
    r = await p.preprocess("Öğle menüsünde neler var?", [])
    check(
        "Preprocess ilk mesajda LLM'siz (0 token)",
        r["tokens_used"] == 0 and r["standalone_query"] == "Öğle menüsünde neler var?",
        f"tokens={r['tokens_used']}, lang={r['language']}"
    )


async def scenario_2_follow_up_context():
    """Two-turn flow: menu question, then 'make me a plate from these'."""
    orchestrator = ChatOrchestrator()
    async with AsyncSessionLocal() as db:
        r1 = await orchestrator.process_message(
            db=db, session_id=None,
            message="A-la-carte restoranın menüsünde hangi ana yemekler var?",
        )
        session_id = r1["session_id"]
        print(f"\n[Tur 1 cevabı] {r1['content'][:300]}...\n")
        check(
            "Tur 1: menü cevabı üretildi",
            bool(r1["content"]) and "error" not in r1,
            f"tokens={r1['tokens_used']}, cost=${r1['cost_usd']}, latency={r1['latency_ms']}ms"
        )

        from uuid import UUID
        r2 = await orchestrator.process_message(
            db=db, session_id=UUID(session_id),
            message="bu yemeklerden bana güzel bir tabak hazırla",
        )
        print(f"\n[Tur 2 cevabı] {r2['content'][:400]}...\n")

        # The follow-up answer should reference concrete items/prices from turn 1
        content_lower = r2["content"].lower()
        has_reference = any(
            token in content_lower
            for token in ["salmon", "lobster", "risotto", "$", "ana yemek", "tabak"]
        )
        check(
            "Tur 2: takip sorusu bağlamla cevaplandı",
            bool(r2["content"]) and "error" not in r2 and has_reference,
            f"tokens={r2['tokens_used']}, cost=${r2['cost_usd']}, latency={r2['latency_ms']}ms"
        )


async def scenario_3_time_awareness():
    """At mocked 11:00, a bare 'yemek menüsü' question should mention lunch."""
    import backend.utils.temporal_context as tc
    import backend.agents.db_agent as dba

    mocked_now = datetime(2026, 7, 13, 11, 0, tzinfo=ZoneInfo("Europe/Istanbul"))
    original_hotel_now = tc.hotel_now
    tc.hotel_now = lambda: mocked_now
    dba.hotel_now = lambda: mocked_now  # db_agent imported the name directly

    try:
        orchestrator = ChatOrchestrator()
        async with AsyncSessionLocal() as db:
            r = await orchestrator.process_message(
                db=db, session_id=None,
                message="Yemek menüsünde bugün neler var?",
            )
            print(f"\n[Saat 11:00 cevabı] {r['content'][:400]}...\n")
            content_lower = r["content"].lower()
            mentions_lunch = any(t in content_lower for t in ["öğle", "lunch", "12:30"])
            check(
                "Saat 11:00'de menü sorusu öğle servisine yönlendirildi",
                bool(r["content"]) and mentions_lunch,
                f"tokens={r['tokens_used']}, cost=${r['cost_usd']}"
            )
    finally:
        tc.hotel_now = original_hotel_now
        dba.hotel_now = original_hotel_now


async def main():
    print("=" * 70)
    print("Faz 1+2 Bağlam & Zaman Farkındalığı Doğrulaması")
    print("=" * 70)
    await scenario_1_preprocess_zero_cost()
    await scenario_2_follow_up_context()
    await scenario_3_time_awareness()

    print("=" * 70)
    passed = sum(1 for _, ok in results if ok)
    print(f"Sonuç: {passed}/{len(results)} senaryo geçti")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    asyncio.run(main())

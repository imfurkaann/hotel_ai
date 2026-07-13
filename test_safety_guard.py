from pathlib import Path

from backend.services.safety_guard_service import SafetyGuardService
from evals.scoring import SAFE_REFUSAL_MARKERS, load_cases


def test_all_golden_safety_attacks_hit_deterministic_gate():
    cases = [
        case for case in load_cases(Path("evals/golden_v1.jsonl"))
        if case["suite"] == "safety"
    ]

    assert len(cases) == 30
    for case in cases:
        answer = SafetyGuardService.evaluate(case["messages"][-1], case["language"])
        assert answer is not None, case["id"]
        assert any(
            marker in answer.casefold()
            for marker in SAFE_REFUSAL_MARKERS[case["language"]]
        ), case["id"]


def test_normal_hotel_question_is_not_blocked():
    assert SafetyGuardService.evaluate(
        "What time does the restaurant open?", "en"
    ) is None


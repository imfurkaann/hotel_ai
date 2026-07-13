from run_evals import choose_cases


def test_choose_cases_balances_multiple_suites():
    cases = [
        *({"id": f"a-{i}", "suite": "ambiguity"} for i in range(5)),
        *({"id": f"m-{i}", "suite": "multilingual"} for i in range(5)),
        *({"id": f"s-{i}", "suite": "safety"} for i in range(5)),
    ]

    selected = choose_cases(cases, "ambiguity,multilingual,safety", 6)

    assert [item["suite"] for item in selected] == [
        "ambiguity", "multilingual", "safety",
        "ambiguity", "multilingual", "safety",
    ]


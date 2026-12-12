from run_evals import choose_cases, failed_ids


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



def test_choose_cases_keeps_only_given_ids_in_dataset_order():
    cases = [{"id": f"c-{i}", "suite": "factual"} for i in range(4)]

    selected = choose_cases(cases, None, None, ids={"c-3", "c-1"})

    assert [item["id"] for item in selected] == ["c-1", "c-3"]


def test_failed_ids_reads_a_graded_report():
    graded = {"graded": [
        {"id": "a", "verdict": "ok"},
        {"id": "b", "verdict": "invented"},
        {"id": "c", "verdict": "incomplete"},
    ]}

    assert failed_ids(graded) == {"b", "c"}

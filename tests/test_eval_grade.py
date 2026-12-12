from evals.grade import compare


def test_compare_lists_fixed_and_broken_cases_present_in_both_runs():
    before = {"graded": [
        {"id": "a", "verdict": "ok"},
        {"id": "b", "verdict": "invented"},
        {"id": "c", "verdict": "ok"},
        {"id": "only-before", "verdict": "invented"},
    ]}
    after = {"graded": [
        {"id": "a", "verdict": "incomplete"},
        {"id": "b", "verdict": "ok"},
        {"id": "c", "verdict": "ok"},
        {"id": "only-after", "verdict": "ok"},
    ]}

    assert compare(before, after) == {"fixed": ["b"], "broken": ["a"]}

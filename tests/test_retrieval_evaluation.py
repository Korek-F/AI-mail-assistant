from agent_project.evaluation.retrieval import (
    evaluate_question,
    format_report,
    load_questions,
)

RESULTS = {
    "first": ["x.md#one", "x.md#two"],
    "second": ["z.md#other", "y.md#two"],
    "third": ["z.md#other"],
    "fourth": ["z.md#other"],
}


def fake_search(query: str, limit: int) -> list[dict]:
    return [{"source": s, "text": "", "score": 0.5} for s in RESULTS[query][:limit]]


def question(text: str, sources: list[str]) -> dict:
    decision = "answer" if sources else "abstain"
    return {
        "id": text,
        "question": text,
        "expected_decision": decision,
        "expected_sources": sources,
    }


def test_result_per_question_and_hit_rate() -> None:
    questions = [
        question("first", ["x.md#one"]),
        question("second", ["x.md#two", "y.md#two"]),
        question("third", ["x.md#missing"]),
        question("fourth", []),
    ]
    results = [evaluate_question(question=q, search=fake_search) for q in questions]

    assert [r["result"] for r in results] == ["hit (1)", "hit (2)", "miss", "n/a"]
    report = format_report(results=results)
    assert "hit@3: 2/3 = 0.67" in report
    assert "| first | answer | first |" in report


def test_question_file_has_required_cases() -> None:
    questions = load_questions()
    decisions = [q["expected_decision"] for q in questions]

    assert len(questions) >= 10
    assert decisions.count("abstain") >= 3
    assert len({q["id"] for q in questions}) == len(questions)
    for q in questions:
        assert bool(q["expected_sources"]) == (q["expected_decision"] != "abstain")

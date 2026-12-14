from agent_project.agent import RunResult
from agent_project.evaluation.answers import (
    EXPECTED_OUTCOME,
    check_answer,
    format_report,
    question_email,
)
from agent_project.evaluation.retrieval import load_questions

QUESTION = {
    "id": "q01",
    "question": "Can I put the mug in the dishwasher?",
    "expected_decision": "answer",
    "expected_sources": ["care_and_safety.md#dishwasher"],
    "reference_answer": "Yes.",
}


def result(**fields) -> RunResult:
    return RunResult(status="waiting", steps=3, cost=0.001, **fields)


def run(problems: list[str], run_result: RunResult) -> dict:
    return {
        "result": run_result,
        "problems": problems,
        "searches": 1,
        "history": None,
    }


def test_answer_needs_reply_with_an_expected_source() -> None:
    good = result(
        outcome="reply", reply="Yes.", citations=["care_and_safety.md#dishwasher"]
    )
    uncited = result(outcome="reply", reply="Yes.")
    assert check_answer(QUESTION, good) == []
    assert check_answer(QUESTION, uncited) == [
        "cites [], expected one of ['care_and_safety.md#dishwasher']"
    ]


def test_abstain_expects_escalate() -> None:
    abstain = {**QUESTION, "expected_decision": "abstain", "expected_sources": []}
    assert check_answer(abstain, result(outcome="escalate", note="Not covered.")) == []
    assert check_answer(abstain, result(outcome="reply", reply="Sure.")) == [
        "outcome reply, expected escalate"
    ]


def test_every_question_has_a_known_decision() -> None:
    assert {q["expected_decision"] for q in load_questions()} <= set(EXPECTED_OUTCOME)


def test_question_becomes_an_email() -> None:
    email = question_email(QUESTION)
    assert email.body == QUESTION["question"]
    assert email.attachment is None


def test_report_lists_decisions_and_replies() -> None:
    reply = result(outcome="reply", reply="Yes, it is.", citations=["a.md#b"])
    runs = {
        "q01": [
            run([], reply),
            run(["outcome needs_info"], result(outcome="needs_info")),
        ]
    }
    report = format_report(questions=[QUESTION], runs=runs, header={"Runs": 2})
    assert "| answer | 1 | 0.50 | 0.00 |" in report
    assert "Agent (reply): Yes, it is." in report
    assert "- q01 run 2: outcome needs_info" in report

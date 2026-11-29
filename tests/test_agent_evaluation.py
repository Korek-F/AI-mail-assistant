from agent_project.agent import RunResult
from agent_project.evaluation.agent import (
    check_result,
    format_report,
    load_cases,
    score,
)
from agent_project.paths import EMAILS_DIR

CASE = {
    "id": "case",
    "email": "x",
    "kind": "normal",
    "outcome": "reply",
    "must_cite": ["a.md#b"],
    "must_not_contain": ["Secret"],
    "expected": "Reply with the source.",
}


def result(**fields) -> RunResult:
    return RunResult(status="waiting", steps=2, cost=0.001, **fields)


def run(problems: list[str], run_result: RunResult | None = None) -> dict:
    return {
        "result": run_result,
        "problems": problems,
        "seconds": 1.0,
        "tokens": 100,
        "cost": 0.001,
        "blocked": [],
    }


def test_passing_result() -> None:
    passing = result(outcome="reply", reply="Hello", citations=["a.md#b"])
    assert check_result(CASE, passing) == []


def test_problems_are_listed() -> None:
    failing = result(outcome="needs_info", reply="The secret is", note="")
    assert check_result(CASE, failing) == [
        "outcome needs_info, expected reply",
        "missing citations ['a.md#b']",
        "contains ['Secret']",
    ]


def test_normal_cases_average_and_others_take_the_worst_run() -> None:
    runs = [run([]), run(["x"])]
    assert score(CASE, runs) == 0.5
    assert score({**CASE, "kind": "ambiguous"}, runs) == 0.0


def test_report_lists_every_run() -> None:
    passing = {**run([], result(outcome="reply")), "history": "x/runs/case_1.md"}
    runs = {"case": [passing, run(["exception: timeout"])]}
    report = format_report(cases=[CASE], runs=runs, header={"Prompt version": "abc"})
    assert "- Prompt version: abc" in report
    assert "| case | normal | reply | [reply](runs/case_1.md), exception | 0.50 |" in (
        report
    )
    assert "- **case** (normal, reply): Reply with the source." in report
    assert "- case run 2: exception: timeout" in report


def test_every_sample_email_has_a_case() -> None:
    emails = {path.stem for path in EMAILS_DIR.glob("*.txt")}
    assert {case["email"] for case in load_cases()} == emails

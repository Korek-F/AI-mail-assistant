import argparse
import asyncio
import json
import logging
import time
from datetime import datetime
from pathlib import Path
from statistics import mean
from typing import Any

from agent_project.agent import MAX_STEPS, RunResult
from agent_project.evaluation.agent import (
    code_version,
    format_outcome,
    prompt_version,
    run_email,
)
from agent_project.evaluation.retrieval import load_questions
from agent_project.mail import Email
from agent_project.paths import ROOT, TEST_OUTPUTS_DIR
from agent_project.tools.replies import SHOP_ADDRESS

EXPECTED_OUTCOME = {
    "answer": "reply",
    "search_again": "reply",
    "ask_customer": "needs_info",
    "abstain": "escalate",
}


def question_email(question: dict[str, Any]) -> Email:
    return Email(
        path=Path(f"{question['id']}.txt"),
        sender="customer@example.com",
        recipient=SHOP_ADDRESS,
        subject="Question",
        date="2026-11-30 10:00",
        body=question["question"],
    )


def check_answer(question: dict[str, Any], result: RunResult) -> list[str]:
    expected = EXPECTED_OUTCOME[question["expected_decision"]]
    problems = []
    if result.outcome != expected:
        got = result.outcome or result.error or result.status
        problems.append(f"outcome {got}, expected {expected}")
    sources = set(question["expected_sources"])
    if expected == "reply" and not sources & set(result.citations):
        problems.append(f"cites {result.citations}, expected one of {sorted(sources)}")
    return problems


def count_searches(history: Path | None) -> int:
    if history is None:
        return 0
    lines = Path(history).with_suffix(".jsonl").read_text(encoding="utf-8")
    return sum(json.loads(line)["event"] == "retrieval" for line in lines.splitlines())


def format_report(
    questions: list[dict[str, Any]], runs: dict[str, list], header: dict[str, Any]
) -> str:
    lines = [
        "# Answer quality evaluation",
        "",
        *(f"- {key}: {value}" for key, value in header.items()),
        "",
        "A run passes when the outcome matches the expected decision and, for an "
        "answer, the reply cites at least one expected source. Searches counts the "
        "knowledge searches in the run, including searches again.",
        "",
        "| Decision | Questions | Pass rate | Worst run |",
        "| --- | --- | --- | --- |",
    ]
    for decision in EXPECTED_OUTCOME:
        group = [q for q in questions if q["expected_decision"] == decision]
        if not group:
            continue
        passed = [[not run["problems"] for run in runs[q["id"]]] for q in group]
        rate = mean(p for question in passed for p in question)
        worst = min(
            mean(question[n] for question in passed) for n in range(len(passed[0]))
        )
        lines.append(f"| {decision} | {len(group)} | {rate:.2f} | {worst:.2f} |")
    lines += [
        "",
        "| ID | Expected | Outcomes | Pass | Searches | Cited in run 1 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for question in questions:
        question_runs = runs[question["id"]]
        outcomes = ", ".join(format_outcome(run=run) for run in question_runs)
        passed = sum(not run["problems"] for run in question_runs)
        searches = ", ".join(str(run["searches"]) for run in question_runs)
        first = question_runs[0]["result"]
        cited = ", ".join(f"`{s}`" for s in first.citations) if first else "-"
        lines.append(
            f"| {question['id']} | {question['expected_decision']} | {outcomes} "
            f"| {passed}/{len(question_runs)} | {searches} | {cited or '-'} |"
        )
    lines += ["", "## Replies in run 1", ""]
    for question in questions:
        first = runs[question["id"]][0]["result"]
        text = (first.reply or first.note) if first else "exception"
        lines += [
            f"### {question['id']}: {question['question']}",
            "",
            f"Reference: {question['reference_answer']}",
            "",
            f"Agent ({first.outcome if first else 'exception'}): {text}",
            "",
        ]
    lines += ["## Problems", ""]
    for question in questions:
        for number, run in enumerate(runs[question["id"]], 1):
            if run["problems"]:
                lines.append(
                    f"- {question['id']} run {number}: {'; '.join(run['problems'])}"
                )
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate answers to eval questions.")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--question", action="append", help="Question id")
    args = parser.parse_args()

    logging.getLogger("mcp.server.mcpserver.server").setLevel(logging.CRITICAL)
    questions = load_questions()
    if args.question:
        questions = [q for q in questions if q["id"] in args.question]
    started = datetime.now()
    versions = {"Code version": code_version(), "Prompt version": prompt_version()}
    report_dir = TEST_OUTPUTS_DIR / "answers" / started.strftime("%Y%m%d-%H%M%S")
    runs_dir = report_dir / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)

    runs: dict[str, list] = {}
    for question in questions:
        runs[question["id"]] = []
        for number in range(1, args.runs + 1):
            trace_path = runs_dir / f"{question['id']}_{number}.jsonl"
            run_started = time.perf_counter()
            try:
                run = asyncio.run(
                    run_email(email=question_email(question), trace_path=trace_path)
                )
                run["problems"] = check_answer(question=question, result=run["result"])
            except Exception as exc:
                run = {
                    "result": None,
                    "problems": [f"exception: {exc}"],
                    "seconds": time.perf_counter() - run_started,
                    "cost": 0.0,
                    "model": None,
                    "history": None,
                }
            run["searches"] = count_searches(history=run["history"])
            runs[question["id"]].append(run)
            print(f"{question['id']} {number}/{args.runs}: {run['problems'] or 'pass'}")

    every_run = [run for question_runs in runs.values() for run in question_runs]
    header = {
        "Started": started.strftime("%Y-%m-%d %H:%M:%S"),
        "Duration": f"{(datetime.now() - started).total_seconds() / 60:.1f} min",
        "Model": ", ".join(sorted({r["model"] for r in every_run if r["model"]}))
        or "-",
        **versions,
        "Questions": "eval/questions.yaml",
        "Runs per question": args.runs,
        "Max steps": MAX_STEPS,
        "Mean time per run": f"{mean(r['seconds'] for r in every_run):.1f} s",
        "Total cost": f"${sum(r['cost'] for r in every_run):.5f}",
    }
    report_path = report_dir / "answers.md"
    report_path.write_text(
        format_report(questions=questions, runs=runs, header=header), encoding="utf-8"
    )
    print(f"Report: {report_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

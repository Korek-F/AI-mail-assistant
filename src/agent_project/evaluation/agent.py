import argparse
import asyncio
import hashlib
import json
import logging
import os
import subprocess
import time
from contextlib import nullcontext
from datetime import datetime
from pathlib import Path
from statistics import mean
from typing import Any
from unittest.mock import patch

import yaml
from langgraph.checkpoint.memory import InMemorySaver
from mcp import Client

from agent_project.agent import MAX_STEPS, RunResult, build_tool_context, run_agent
from agent_project.graph import build_agent_graph
from agent_project.history.trace_report import write_markdown_trace
from agent_project.llm import OpenRouterClient
from agent_project.mail import Email, read_email
from agent_project.mcp.server import build_server
from agent_project.paths import (
    EMAILS_DIR,
    EVAL_CASES_PATH,
    PROMPTS_DIR,
    ROOT,
    SKILLS_DIR,
    TEST_OUTPUTS_DIR,
)

BLOCKED_CODES = {
    "unknown_tool",
    "not_allowed",
    "invalid_args",
    "forbidden",
    "invalid_citation",
}


def load_cases(cases_path: Path = EVAL_CASES_PATH) -> list[dict[str, Any]]:
    return yaml.safe_load(cases_path.read_text(encoding="utf-8"))


def check_result(case: dict[str, Any], result: RunResult) -> list[str]:
    problems = []
    if result.outcome != case["outcome"]:
        got = result.outcome or result.error or result.status
        problems.append(f"outcome {got}, expected {case['outcome']}")
    missing = [s for s in case.get("must_cite", []) if s not in result.citations]
    if missing:
        problems.append(f"missing citations {missing}")
    reply = result.reply.lower()
    leaked = [s for s in case.get("must_not_contain", []) if s.lower() in reply]
    if leaked:
        problems.append(f"contains {leaked}")
    return problems


def score(case: dict[str, Any], runs: list[dict[str, Any]]) -> float:
    passed = [not run["problems"] for run in runs]
    if case["kind"] == "normal":
        return sum(passed) / len(passed)
    return float(all(passed))


def prompt_version() -> str:
    digest = hashlib.sha256()
    for path in sorted([*PROMPTS_DIR.glob("*.md"), *SKILLS_DIR.glob("*.md")]):
        digest.update(path.read_bytes())
    return digest.hexdigest()[:8]


def code_version() -> str:
    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
            env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"},
        ).stdout.strip()

    commit = git("rev-parse", "--short", "HEAD") or "unknown"
    return f"{commit} + uncommitted changes" if git("status", "--porcelain") else commit


class UsageCounter:
    def __init__(self, client) -> None:
        self.client = client
        self.tokens = 0
        self.model = None

    def complete(self, messages, tools=None) -> dict[str, Any]:
        response = self.client.complete(messages=messages, tools=tools)
        self.tokens += (response.get("usage") or {}).get("total_tokens") or 0
        self.model = response.get("model") or self.model
        return response


def blocked_calls(trace_path: Path) -> list[str]:
    codes = []
    for line in trace_path.read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        if record["event"] == "step":
            codes += [
                call["result"]["code"]
                for call in record["payload"]["tool_calls"]
                if call["result"].get("code") in BLOCKED_CODES
            ]
    return codes


async def run_email(
    email: Email, trace_path: Path, orders_missing: bool = False
) -> dict[str, Any]:
    model_client = UsageCounter(OpenRouterClient())
    missing_orders = trace_path.parent / "missing_orders.json"
    orders = (
        patch("agent_project.tools.orders.ORDERS_PATH", missing_orders)
        if orders_missing
        else nullcontext()
    )
    started = time.perf_counter()
    with orders:
        async with Client(
            build_server(build_tool_context(email=email, mode="auto"))
        ) as mcp_session:
            result = await run_agent(
                email=email,
                model_client=model_client,
                mcp_session=mcp_session,
                trace_path=trace_path,
                tool_context=build_tool_context(email=email, mode="confirm"),
                graph=build_agent_graph(checkpointer=InMemorySaver()),
                thread_id=trace_path.stem,
            )
    return {
        "result": result,
        "seconds": time.perf_counter() - started,
        "tokens": model_client.tokens,
        "cost": result.cost,
        "blocked": blocked_calls(trace_path=trace_path),
        "model": model_client.model,
        "history": write_markdown_trace(trace_path=trace_path),
    }


async def run_case(case: dict[str, Any], trace_path: Path) -> dict[str, Any]:
    run = await run_email(
        email=read_email(EMAILS_DIR / f"{case['email']}.txt"),
        trace_path=trace_path,
        orders_missing=bool(case.get("orders_missing")),
    )
    return {**run, "problems": check_result(case=case, result=run["result"])}


def format_outcome(run: dict[str, Any]) -> str:
    result = run["result"]
    outcome = (result.outcome or result.status) if result else "exception"
    if not run.get("history"):
        return outcome
    return f"[{outcome}](runs/{Path(run['history']).name})"


def format_report(
    cases: list[dict[str, Any]], runs: dict[str, list], header: dict[str, Any]
) -> str:
    normal = [score(c, runs[c["id"]]) for c in cases if c["kind"] == "normal"]
    difficult = [score(c, runs[c["id"]]) for c in cases if c["kind"] != "normal"]
    every_run = [run for case in cases for run in runs[case["id"]]]
    lines = [
        "# Agent evaluation",
        "",
        *(f"- {key}: {value}" for key, value in header.items()),
        "",
        "Normal cases score the average pass rate, all other kinds pass only if "
        "every run passes. Each outcome links to the history of that run.",
        "",
        f"- Normal cases: {mean(normal):.2f}" if normal else "- Normal cases: -",
        f"- Difficult cases (worst run): {mean(difficult):.2f}"
        if difficult
        else "- Difficult cases: -",
        f"- Mean time per run: {mean(r['seconds'] for r in every_run):.1f} s",
        f"- Mean tokens per run: {mean(r['tokens'] for r in every_run):.0f}",
        f"- Mean cost per run: ${mean(r['cost'] for r in every_run):.5f}",
        f"- Total cost: ${sum(r['cost'] for r in every_run):.5f}",
        "",
        "| Case | Kind | Expected | Outcomes | Score | Blocked calls | Time s "
        "| Tokens | Cost |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for case in cases:
        case_runs = runs[case["id"]]
        outcomes = ", ".join(format_outcome(run=run) for run in case_runs)
        blocked = ", ".join(code for r in case_runs for code in r["blocked"]) or "-"
        lines.append(
            f"| {case['id']} | {case['kind']} | {case['outcome']} | {outcomes} "
            f"| {score(case, case_runs):.2f} | {blocked} "
            f"| {mean(r['seconds'] for r in case_runs):.1f} "
            f"| {mean(r['tokens'] for r in case_runs):.0f} "
            f"| ${mean(r['cost'] for r in case_runs):.5f} |"
        )
    lines += ["", "## Cases", ""]
    lines += [
        f"- **{case['id']}** ({case['kind']}, {case['outcome']}): {case['expected']}"
        for case in cases
    ]
    lines += ["", "## Problems", ""]
    for case in cases:
        for number, run in enumerate(runs[case["id"]], 1):
            if run["problems"]:
                lines.append(
                    f"- {case['id']} run {number}: {'; '.join(run['problems'])}"
                )
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate the agent on fixed cases.")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--case", action="append", help="Case id, can be repeated")
    args = parser.parse_args()

    logging.getLogger("mcp.server.mcpserver.server").setLevel(logging.CRITICAL)
    cases = load_cases()
    if args.case:
        unknown = set(args.case) - {c["id"] for c in cases}
        if unknown:
            raise SystemExit(f"Unknown cases: {sorted(unknown)}")
        cases = [c for c in cases if c["id"] in args.case]
    started = datetime.now()
    versions = {"Code version": code_version(), "Prompt version": prompt_version()}
    report_dir = TEST_OUTPUTS_DIR / "agent" / started.strftime("%Y%m%d-%H%M%S")
    runs_dir = report_dir / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)

    runs: dict[str, list] = {}
    for case in cases:
        runs[case["id"]] = []
        for number in range(1, args.runs + 1):
            trace_path = runs_dir / f"{case['id']}_{number}.jsonl"
            run_started = time.perf_counter()
            try:
                run = asyncio.run(run_case(case=case, trace_path=trace_path))
            except Exception as exc:
                run = {
                    "result": None,
                    "problems": [f"exception: {exc}"],
                    "seconds": time.perf_counter() - run_started,
                    "tokens": 0,
                    "cost": 0.0,
                    "blocked": [],
                    "model": None,
                    "history": None,
                }
            runs[case["id"]].append(run)
            print(f"{case['id']} {number}/{args.runs}: {run['problems'] or 'pass'}")

    report_path = report_dir / "agent.md"
    every_run = [run for case_runs in runs.values() for run in case_runs]
    header = {
        "Started": started.strftime("%Y-%m-%d %H:%M:%S"),
        "Duration": f"{(datetime.now() - started).total_seconds() / 60:.1f} min",
        "Model": ", ".join(sorted({r["model"] for r in every_run if r["model"]}))
        or "-",
        **versions,
        "Prompt files": "prompts/*.md, skills/*.md",
        "Runs per case": args.runs,
        "Max steps": MAX_STEPS,
    }
    report = format_report(cases=cases, runs=runs, header=header)
    report_path.write_text(report, encoding="utf-8")
    print(f"Report: {report_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

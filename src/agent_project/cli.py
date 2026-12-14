import argparse
import asyncio
from datetime import datetime
from pathlib import Path

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from agent_project.agent import MAX_STEPS, RunResult, build_tool_context, run_agent
from agent_project.graph import build_agent_graph
from agent_project.history.trace_report import write_markdown_trace
from agent_project.llm import OpenRouterClient
from agent_project.mail import Email, read_email
from agent_project.mcp.client import stdio_server
from agent_project.paths import CHECKPOINTS_PATH, EMAILS_DIR, ROOT, TRACES_DIR
from agent_project.tools.base import Mode

CHOICES = {"s": "send", "r": "reject", "c": "revise"}


def ask_owner(run_result: RunResult) -> dict[str, str]:
    if run_result.outcome == "escalate":
        print(f"\nEscalated: {run_result.note}")
        return {"action": "reject"}
    print(f"\n--- Proposed reply ---\n{run_result.reply.rstrip()}\n")
    while True:
        try:
            key = input("[s]end / [r]eject / [c]hange: ").strip().lower()
            if key == "c":
                return {"action": "revise", "feedback": input("What should change? ")}
            if key in CHOICES:
                return {"action": CHOICES[key]}
        except (EOFError, KeyboardInterrupt):
            return {"action": "reject"}


async def run(email: Email, trace_path: Path, max_steps: int, mode: Mode) -> RunResult:
    tool_context = build_tool_context(email=email, mode=mode)
    CHECKPOINTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    async with (
        AsyncSqliteSaver.from_conn_string(str(CHECKPOINTS_PATH)) as checkpointer,
        stdio_server(ctx=tool_context) as mcp_session,
    ):
        graph = build_agent_graph(checkpointer=checkpointer)
        owner_decision = None
        while True:
            run_result = await run_agent(
                email=email,
                model_client=OpenRouterClient(),
                mcp_session=mcp_session,
                trace_path=trace_path,
                tool_context=tool_context,
                graph=graph,
                thread_id=trace_path.stem,
                max_steps=max_steps,
                owner_decision=owner_decision,
            )
            if run_result.status != "waiting":
                return run_result
            owner_decision = ask_owner(run_result)


def main() -> None:
    parser = argparse.ArgumentParser(description="Draft a reply to one email.")
    parser.add_argument("email", help="Email name in data/emails, e.g. order_status")
    parser.add_argument("--max-steps", type=int, default=MAX_STEPS)
    parser.add_argument("--mode", choices=["auto", "confirm"], default="confirm")
    args = parser.parse_args()
    if not 1 <= args.max_steps <= 12:
        raise SystemExit("--max-steps must be between 1 and 12.")
    path = EMAILS_DIR / f"{Path(args.email).stem}.txt"
    if not path.is_file():
        raise SystemExit(f"{path.relative_to(ROOT)} not found.")

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    trace_path = TRACES_DIR / f"{stamp}_{path.stem}.jsonl"
    result = asyncio.run(
        run(read_email(path), trace_path, max_steps=args.max_steps, mode=args.mode)
    )
    print(f"\n{result.status}: {result.error or result.outcome} ({result.choice})")
    print(f"Trace: {write_markdown_trace(trace_path).relative_to(ROOT)}")
    if result.reply and result.choice != "reject":
        print(f"\n{result.reply}")


if __name__ == "__main__":
    main()

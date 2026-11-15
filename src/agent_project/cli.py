import argparse
import asyncio
from datetime import datetime
from pathlib import Path

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from agent_project.agent import (
    MAX_STEPS,
    RunResult,
    build_tool_context,
    resume_agent_run,
    start_agent_run,
)
from agent_project.graph import build_agent_graph
from agent_project.llm import OpenRouterClient
from agent_project.mail import Email, read_email
from agent_project.mcp_client import stdio_server
from agent_project.paths import (
    CHECKPOINTS_PATH,
    DRAFTS_DIR,
    EMAILS_DIR,
    ROOT,
    SENT_DIR,
    TRACES_DIR,
)
from agent_project.tools import ToolContext
from agent_project.tools.base import Mode
from agent_project.tools.replies import SHOP_ADDRESS
from agent_project.trace_report import write_markdown_trace

CHOICES = {"s": "send", "r": "reject", "c": "revise"}


def load_email(args: argparse.Namespace) -> Email:
    if args.text is not None:
        if not args.text.strip():
            raise SystemExit("Email text is empty.")
        return Email(
            path=Path("custom.txt"),
            sender=args.sender,
            recipient=SHOP_ADDRESS,
            subject=args.subject,
            date=datetime.now().strftime("%Y-%m-%d %H:%M"),
            body=args.text.strip(),
        )

    name = Path(args.file).name
    if not name.endswith(".txt"):
        name += ".txt"
    path = EMAILS_DIR / name
    if not path.is_file():
        available = ", ".join(p.name for p in sorted(EMAILS_DIR.glob("*.txt")))
        raise SystemExit(f"Email {name} not found. Available: {available}")
    try:
        return read_email(path)
    except ValueError as error:
        raise SystemExit(str(error)) from error


def ask_owner_for_decision(
    run_result: RunResult, tool_context: ToolContext
) -> dict[str, str]:
    if run_result.outcome == "escalate":
        print(f"\n--- Escalated to you ---\n{run_result.note}\n")
        try:
            text = input("Your reply to the customer (empty closes it): ").strip()
        except (EOFError, KeyboardInterrupt):
            text = ""
        return {"action": "send", "text": text} if text else {"action": "reject"}
    print("\n--- Proposed reply ---")
    print(f"To:      {tool_context.sender}")
    print(f"Subject: Re: {tool_context.subject}\n")
    print(run_result.reply.rstrip())
    print("----------------------")
    while True:
        try:
            key = input("[s]end / [r]eject / [c]hange: ").strip().lower()
            if key == "c":
                feedback = input("What should change? ").strip()
                if feedback:
                    return {"action": "revise", "feedback": feedback}
            elif key in CHOICES:
                return {"action": CHOICES[key]}
        except (EOFError, KeyboardInterrupt):
            print()
            return {"action": "reject"}


async def run_email_with_mcp(
    email: Email, trace_path: Path, max_steps: int, mode: Mode
) -> RunResult:
    tool_context = build_tool_context(email=email, mode=mode)
    model_client = OpenRouterClient()
    thread_id = trace_path.stem
    CHECKPOINTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    async with (
        AsyncSqliteSaver.from_conn_string(str(CHECKPOINTS_PATH)) as checkpointer,
        stdio_server(ctx=tool_context) as mcp_session,
    ):
        graph = build_agent_graph(checkpointer=checkpointer)
        run_result = await start_agent_run(
            email=email,
            model_client=model_client,
            mcp_session=mcp_session,
            trace_path=trace_path,
            tool_context=tool_context,
            graph=graph,
            thread_id=thread_id,
            max_steps=max_steps,
        )
        while run_result.status == "waiting":
            run_result = await resume_agent_run(
                owner_decision=ask_owner_for_decision(
                    run_result=run_result, tool_context=tool_context
                ),
                model_client=model_client,
                mcp_session=mcp_session,
                trace_path=trace_path,
                tool_context=tool_context,
                graph=graph,
                thread_id=thread_id,
                max_steps=max_steps,
            )
        return run_result


def main() -> None:
    parser = argparse.ArgumentParser(description="Draft a reply to one email.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "file", nargs="?", help="Email file name in data/emails, e.g. order_status"
    )
    source.add_argument("--text", help="Your own email body")
    parser.add_argument("--sender", default="customer@example.com")
    parser.add_argument("--subject", default="Customer question")
    parser.add_argument("--max-steps", type=int, default=MAX_STEPS)
    parser.add_argument("--mode", choices=["auto", "confirm"], default="confirm")
    args = parser.parse_args()

    if not 1 <= args.max_steps <= 12:
        raise SystemExit("--max-steps must be between 1 and 12.")

    email = load_email(args)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    trace_path = TRACES_DIR / f"{stamp}_{email.path.stem}.jsonl"
    result = asyncio.run(
        run_email_with_mcp(
            email=email, trace_path=trace_path, max_steps=args.max_steps, mode=args.mode
        )
    )
    report_path = write_markdown_trace(trace_path)

    print(f"Status:  {result.status}")
    print(f"Steps:   {result.steps}")
    print(f"Cost:    ${result.cost:.5f}")
    print(f"Trace:   {trace_path.relative_to(ROOT)}")
    print(f"Report:  {report_path.relative_to(ROOT)}")
    if result.error:
        print(f"Error:   {result.error}")
        return
    print(f"Outcome: {result.outcome}")
    print(f"Note:    {result.note}")
    if result.citations:
        print(f"Sources: {', '.join(result.citations)}")
    if result.choice:
        print(f"Choice:  {result.choice}")
    if result.draft:
        print(f"Draft:   {(DRAFTS_DIR / result.draft).relative_to(ROOT)}")
    if result.sent:
        print(f"Sent:    {(SENT_DIR / result.sent).relative_to(ROOT)}")
    if result.choice == "reject":
        print("\nRejected: nothing was sent or saved.")
        return
    print(f"\n{result.reply}")


if __name__ == "__main__":
    main()

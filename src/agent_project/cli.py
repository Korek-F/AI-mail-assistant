import argparse
import asyncio
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path

from agent_project.agent import MAX_STEPS, RunResult, run_agent, tool_context
from agent_project.llm import OpenRouterClient
from agent_project.mail import Email, read_email
from agent_project.mcp_client import stdio_server
from agent_project.paths import DRAFTS_DIR, EMAILS_DIR, ROOT, SENT_DIR, TRACES_DIR
from agent_project.tools.base import Mode
from agent_project.tools.replies import SHOP_ADDRESS, file_mailer
from agent_project.trace_report import write_markdown_trace

CHOICES = {"s": "send", "d": "draft", "r": "reject"}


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


def ask_user(message: EmailMessage) -> str:
    print("\n--- Proposed reply ---")
    print(f"To:      {message['To']}")
    print(f"Subject: {message['Subject']}\n")
    print(message.get_content().rstrip())
    print("----------------------")
    while True:
        try:
            key = input("[s]end / [d]raft / [r]eject: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            return "reject"
        if key in CHOICES:
            return CHOICES[key]


async def run_with_mcp(
    email: Email, trace_path: Path, max_steps: int, mode: Mode
) -> RunResult:
    ctx = tool_context(email, mode, ask_user, file_mailer(email.path.stem))
    async with stdio_server(ctx) as session:
        return await run_agent(
            email, OpenRouterClient(), session, trace_path, ctx, max_steps
        )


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
    result = asyncio.run(run_with_mcp(email, trace_path, args.max_steps, args.mode))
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

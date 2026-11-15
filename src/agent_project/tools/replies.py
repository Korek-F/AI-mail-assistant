from collections.abc import Callable
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from agent_project.paths import SENT_DIR
from agent_project.tools.base import Tool, ToolContext
from agent_project.tools.drafts import ReplyArgs

SHOP_ADDRESS = "hello@clayandkiln.example"


def build_message(text: str, ctx: ToolContext) -> EmailMessage:
    message = EmailMessage()
    message["From"] = SHOP_ADDRESS
    message["To"] = ctx.sender
    message["Subject"] = f"Re: {ctx.subject}"
    message.set_content(text)
    return message


def file_mailer(name: str) -> Callable[[EmailMessage], str]:
    def send(message: EmailMessage) -> str:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        path = SENT_DIR / f"{stamp}_{Path(name).name}.eml"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as handle:
            handle.write(message.as_string())
        return path.name

    return send


def apply_owner_decision(
    action: str, outcome: str, reply_text: str, tool_context: ToolContext
) -> dict[str, Any]:
    result = {"ok": True, "outcome": outcome, "reply": reply_text, "choice": action}
    if action == "send":
        message = build_message(text=reply_text, ctx=tool_context)
        return {**result, "sent": file_mailer(name=tool_context.name)(message)}
    return result


SEND_REPLY = Tool(
    "Propose the reply to the customer. The shop owner then sends it, rejects "
    "it or asks for changes.",
    ReplyArgs,
    lambda args, ctx: {
        "ok": True,
        "outcome": args.outcome,
        "reply": args.text,
        "citations": args.citations,
    },
)

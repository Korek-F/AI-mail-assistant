from collections.abc import Callable
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from agent_project.paths import SENT_DIR
from agent_project.tools.base import Tool, ToolContext, error
from agent_project.tools.drafts import ReplyArgs, save_draft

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


def send_reply(outcome: str, text: str, ctx: ToolContext) -> dict[str, Any]:
    if ctx.confirm is None or ctx.mailer is None:
        return error("not_allowed", "No user is available to confirm sending.")
    message = build_message(text, ctx)
    choice = ctx.confirm(message)
    result = {"ok": True, "outcome": outcome, "reply": text, "choice": choice}
    if choice == "send":
        return {**result, "sent": ctx.mailer(message)}
    if choice == "draft":
        saved = save_draft(outcome, text, ctx)
        return {**saved, "choice": choice} if saved["ok"] else saved
    return result


SEND_REPLY = Tool(
    "Propose the reply to the customer. The shop owner then sends it, saves it "
    "as a draft or rejects it. This ends the run.",
    ReplyArgs,
    lambda args, ctx: send_reply(args.outcome, args.text, ctx),
)

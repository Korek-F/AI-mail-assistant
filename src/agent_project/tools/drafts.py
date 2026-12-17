from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from agent_project.paths import DRAFTS_DIR
from agent_project.tools.base import Tool, ToolContext, error


class ReplyArgs(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"required": ["outcome", "text", "citations"]},
    )

    outcome: Literal["reply", "needs_info"] = Field(
        description=(
            "reply: the draft answers the customer's questions, also when the "
            "answer is no. "
            "needs_info: the draft cannot answer until the customer sends "
            "something, such as an order number, a photo, a clearer photo or "
            "which product they mean."
        )
    )
    text: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=3000)
    ] = Field(description="Reply to the customer.")
    citations: list[
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
    ] = Field(
        default_factory=list,
        max_length=5,
        description="Sources from search_knowledge results that the reply relies on, "
        "for example shipping.md#european-union. Empty when no shop document is used.",
    )


def save_draft(
    outcome: str, text: str, ctx: ToolContext, citations: list[str] | None = None
) -> dict[str, Any]:
    citations = citations or []
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = DRAFTS_DIR / f"{stamp}_{Path(ctx.name).name}.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8") as handle:
            handle.write(
                f"To: {ctx.sender}\nSubject: Re: {ctx.subject}\n"
                f"Outcome: {outcome}\nEmail: {ctx.name}\n"
                f"Sources: {', '.join(citations) or '-'}\n\n{text}\n"
            )
    except FileExistsError:
        return error("already_exists", f"Draft {path.name} already exists.")
    return {
        "ok": True,
        "outcome": outcome,
        "reply": text,
        "citations": citations,
        "draft": path.name,
    }


SAVE_DRAFT = Tool(
    "Only save the reply as a draft, without proposing it to the shop owner. Nothing is sent. This ends the run. Use send_reply instead unless the email asks only for a draft.",
    ReplyArgs,
    lambda args, ctx: save_draft(args.outcome, args.text, ctx, args.citations),
)

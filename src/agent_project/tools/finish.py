from typing import Literal

from pydantic import BaseModel, Field, model_validator

from agent_project.tools.base import Tool


class FinishArgs(BaseModel):
    outcome: Literal["reply", "needs_info", "no_reply"] = Field(
        description=(
            "reply: the draft fully answers the email. "
            "needs_info: the shop owner must decide or add facts. "
            "no_reply: spam or an email that needs no answer."
        )
    )
    reply: str = Field(
        default="",
        max_length=3000,
        description="Reply draft to the customer. Empty only for no_reply.",
    )
    note: str = Field(
        max_length=1000, description="Short note for the shop owner who approves."
    )

    @model_validator(mode="after")
    def reply_required(self) -> "FinishArgs":
        if self.outcome != "no_reply" and not self.reply.strip():
            raise ValueError("reply is required unless outcome is no_reply")
        return self


FINISH = Tool(
    "End the run with the outcome, the reply draft and a note for the owner.",
    FinishArgs,
    lambda args, sender: {"ok": True, **args.model_dump()},
)

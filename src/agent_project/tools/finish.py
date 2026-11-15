from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from agent_project.tools.base import Tool


class FinishArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome: Literal["no_reply", "escalate"] = Field(
        description="no_reply: spam, an unsafe request or nothing to answer. "
        "escalate: the shop documents or order data do not cover what the customer "
        "needs, or the shop owner must decide."
    )
    note: str = Field(
        max_length=1000,
        description="Short note for the shop owner: why, and for escalate what is "
        "missing.",
    )


FINISH = Tool(
    "End the run without a reply to the customer.",
    FinishArgs,
    lambda args, ctx: {"ok": True, **args.model_dump()},
)

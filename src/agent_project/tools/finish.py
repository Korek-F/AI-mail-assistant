from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from agent_project.tools.base import Tool


class FinishArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome: Literal["no_reply"] = Field(
        description="Always no_reply: spam, an unsafe request or nothing to answer."
    )
    note: str = Field(
        max_length=1000, description="Short note for the shop owner explaining why."
    )


FINISH = Tool(
    "End the run without a reply to the customer.",
    FinishArgs,
    lambda args, ctx: {"ok": True, **args.model_dump()},
)

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from agent_project.tools.base import Tool


class FinishArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome: Literal["no_reply", "escalate"] = Field(
        description="no_reply: spam, an unsafe request or nothing to answer. "
        "escalate: only the shop owner can answer or decide, for example a damage "
        "claim that the photo confirms or a question the shop documents and order "
        "data do not cover. If the customer must send something first, such as a "
        "photo, a clearer photo or an order number, do not escalate: ask the "
        "customer with outcome needs_info."
    )
    note: str = Field(
        max_length=1000,
        description="Short note for the shop owner: why, and for escalate what is "
        "missing.",
    )
    citations: list[
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
    ] = Field(
        default_factory=list,
        max_length=5,
        description="Sources from search_knowledge results that the note relies on, "
        "for example damage_claims.md#small-chips-and-flaws.",
    )


FINISH = Tool(
    "End the run without a reply to the customer.",
    FinishArgs,
    lambda args, ctx: {"ok": True, **args.model_dump()},
)

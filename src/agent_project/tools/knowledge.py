from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from agent_project.tools.base import Tool


class SearchKnowledgeArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
    ] = Field(
        description="One question of the customer, copied in their own words from "
        "the email. Do not rephrase it; the search rewrites it when needed."
    )


SEARCH_KNOWLEDGE = Tool(
    "Search the shop documents (shipping, returns, damage claims, care and safety, "
    "custom orders, products, stock, gift cards, order changes, contact) for one "
    "customer question about shop rules or products. Do not use it for facts about "
    "a specific order; lookup_order gives those. Returns the best matching "
    "fragments with their source names, the queries used and an evidence verdict: "
    "complete or missing (the documents do not cover it). If the answer depends on "
    "something that neither the email nor the order data tells, ask the customer "
    "with outcome needs_info.",
    SearchKnowledgeArgs,
    lambda args, ctx: {"ok": True, **args.model_dump()},
)

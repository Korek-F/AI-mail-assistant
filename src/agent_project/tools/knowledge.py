from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from agent_project.tools.base import Tool


class SearchKnowledgeArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
    ] = Field(description="What to look up, in your own words, in English.")
    customer_question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
    ] = Field(description="The customer's question, as written in the email.")


SEARCH_KNOWLEDGE = Tool(
    "Search the shop documents (shipping, returns, damage claims, care and safety, "
    "custom orders, products, stock, gift cards, order changes, contact). Returns "
    "the best matching fragments with their source names and an evidence verdict: "
    "complete, ambiguous (ask the customer) or missing (the documents do not cover "
    "it).",
    SearchKnowledgeArgs,
    lambda args, ctx: {"ok": True, **args.model_dump()},
)

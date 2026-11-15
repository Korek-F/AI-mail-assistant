from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from agent_project.knowledge.search import search_knowledge
from agent_project.tools.base import Tool


class SearchKnowledgeArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
    ] = Field(description="What to look up, in your own words, in English.")


SEARCH_KNOWLEDGE = Tool(
    "Search the shop documents (shipping, returns, damage claims, care and safety, "
    "custom orders, products, stock, gift cards, order changes, contact). Returns "
    "the 3 best matching fragments with their source names.",
    SearchKnowledgeArgs,
    lambda args, ctx: {"ok": True, "results": search_knowledge(query=args.query)},
)

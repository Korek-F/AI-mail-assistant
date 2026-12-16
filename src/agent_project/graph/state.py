from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypedDict

from mcp import Client
from pydantic import BaseModel

from agent_project.graph.messages import ModelReply
from agent_project.llm import ModelClient
from agent_project.tools import ToolContext


class Retrieval(BaseModel):
    """A knowledge search in progress, carried from tools to retrieve and assess."""

    tool_call_id: str
    question: str
    query: str
    queries: list[str] = []
    results: list[dict[str, Any]] = []


class Proposal(BaseModel):
    """A reply or escalation waiting for the shop owner."""

    tool_call_id: str
    outcome: str
    reply: str = ""
    note: str = ""
    citations: list[str] = []


class AgentState(TypedDict):
    messages: list[dict[str, Any]]
    step: int
    cost: float
    response: ModelReply | None
    finished: dict[str, Any] | None
    proposal: Proposal | None
    retrieval: Retrieval | None
    retrieved_sources: list[str]
    owner_feedback: list[str]
    order_asked: bool


@dataclass(frozen=True)
class RunDependencies:
    model_client: ModelClient
    mcp_session: Client
    tool_context: ToolContext
    trace_path: Path
    tool_schemas: list[dict[str, Any]]
    nudge: str
    max_steps: int
    attachment: Path | None = None

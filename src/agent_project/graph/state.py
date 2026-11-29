from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypedDict

from mcp import Client

from agent_project.llm import ModelClient
from agent_project.tools import ToolContext


class AgentState(TypedDict):
    messages: list[dict[str, Any]]
    step: int
    cost: float
    response: dict[str, Any] | None
    finished: dict[str, Any] | None
    proposal: dict[str, Any] | None
    retrieval: dict[str, Any] | None
    retrieved_sources: list[str]
    citations: list[str]
    owner_feedback: list[str]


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

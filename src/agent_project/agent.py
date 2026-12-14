from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from langgraph.types import Command
from mcp import Client

from agent_project.graph import RunDependencies
from agent_project.history.tracing import append_trace
from agent_project.llm import ModelClient
from agent_project.mail import Email
from agent_project.mcp.client import list_tool_schemas
from agent_project.paths import PROMPTS_DIR
from agent_project.tools import ToolContext, list_skills
from agent_project.tools.base import Mode

MAX_STEPS = 8


def load_prompt(name: str) -> str:
    return (PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8").rstrip()


SYSTEM_PROMPT = load_prompt("system")
NUDGE = load_prompt("nudge")


@dataclass
class RunResult:
    status: str
    steps: int
    cost: float
    outcome: str | None = None
    reply: str = ""
    note: str = ""
    draft: str | None = None
    sent: str | None = None
    choice: str | None = None
    error: str | None = None
    citations: list[str] = field(default_factory=list)


def build_tool_context(email: Email, mode: Mode) -> ToolContext:
    return ToolContext(
        sender=email.sender,
        subject=email.subject,
        name=email.path.stem,
        mode=mode,
    )


def build_initial_messages(email: Email, ending: str) -> list[dict[str, Any]]:
    skills = "\n".join(f"- {name}: {text}" for name, text in list_skills().items())
    attachment = f"Attachment: {email.attachment.name}\n" if email.attachment else ""
    content = (
        "Email to handle:\n<email>\n"
        f"From: {email.sender}\nTo: {email.recipient}\n"
        f"Subject: {email.subject}\nDate: {email.date}\n{attachment}\n"
        f"{email.body}\n</email>"
    )
    return [
        {
            "role": "system",
            "content": SYSTEM_PROMPT.format(skills=skills, ending=ending),
        },
        {"role": "user", "content": content},
    ]


RESULT_FIELDS = ("outcome", "reply", "note", "draft", "sent", "choice", "citations")


def to_run_result(state: dict[str, Any]) -> RunResult:
    if state.get("__interrupt__"):
        status, source = "waiting", state["proposal"].model_dump()
    elif state["finished"]:
        status, source = "finished", state["finished"]
    else:
        status, source = "error", {}
    return RunResult(
        status=status,
        steps=state["step"],
        cost=state["cost"],
        error="step limit reached" if status == "error" else None,
        **{key: source[key] for key in RESULT_FIELDS if key in source},
    )


async def run_agent(
    email: Email,
    model_client: ModelClient,
    mcp_session: Client,
    trace_path: Path,
    tool_context: ToolContext,
    graph,
    thread_id: str | None = None,
    max_steps: int = MAX_STEPS,
    owner_decision: dict[str, str] | None = None,
) -> RunResult:
    ending = load_prompt(f"ending_{tool_context.mode}")
    run_dependencies = RunDependencies(
        model_client=model_client,
        mcp_session=mcp_session,
        tool_context=tool_context,
        trace_path=trace_path,
        tool_schemas=await list_tool_schemas(mcp_session, tool_context.mode),
        nudge=NUDGE.format(ending=ending),
        max_steps=max_steps,
        attachment=email.attachment,
    )
    if owner_decision is not None:
        graph_input = Command(resume=owner_decision)
    else:
        messages = build_initial_messages(email=email, ending=ending)
        append_trace(
            trace_path,
            "run_start",
            {
                "email": email.path.name,
                "mode": tool_context.mode,
                "max_steps": max_steps,
                "messages": messages,
                "tools": run_dependencies.tool_schemas,
            },
        )
        graph_input = {
            "messages": messages,
            "step": 0,
            "cost": 0.0,
            "response": None,
            "finished": None,
            "proposal": None,
            "retrieval": None,
            "retrieved_sources": [],
            "owner_feedback": [],
            "order_found": False,
        }

    config = {"recursion_limit": 2 * max_steps + 5}
    if thread_id:
        config["configurable"] = {"thread_id": thread_id}
    state = await graph.ainvoke(graph_input, config, context=run_dependencies)
    result = to_run_result(state=state)
    if result.status != "waiting":
        append_trace(trace_path, "run_end", result.__dict__)
    return result

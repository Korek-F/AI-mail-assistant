from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from langgraph.types import Command
from mcp import Client

from agent_project.graph import RunDependencies
from agent_project.llm import ModelClient
from agent_project.mail import Email
from agent_project.mcp_client import list_tool_schemas
from agent_project.paths import PROMPTS_DIR
from agent_project.tools import ToolContext, list_skills
from agent_project.tools.base import Mode
from agent_project.tracing import append_trace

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
    content = (
        "Email to handle:\n<email>\n"
        f"From: {email.sender}\nTo: {email.recipient}\n"
        f"Subject: {email.subject}\nDate: {email.date}\n\n{email.body}\n</email>"
    )
    return [
        {
            "role": "system",
            "content": SYSTEM_PROMPT.format(skills=skills, ending=ending),
        },
        {"role": "user", "content": content},
    ]


async def prepare_run_dependencies(
    model_client: ModelClient,
    mcp_session: Client,
    trace_path: Path,
    tool_context: ToolContext,
    max_steps: int,
) -> RunDependencies:
    tool_schemas = await list_tool_schemas(mcp_session, tool_context.mode)
    nudge = NUDGE.format(ending=load_prompt(f"ending_{tool_context.mode}"))
    return RunDependencies(
        model_client=model_client,
        mcp_session=mcp_session,
        tool_context=tool_context,
        trace_path=trace_path,
        tool_schemas=tool_schemas,
        nudge=nudge,
        max_steps=max_steps,
    )


async def run_graph_until_pause_or_end(
    graph,
    graph_input: Any,
    run_dependencies: RunDependencies,
    thread_id: str | None,
) -> RunResult:
    config = {"recursion_limit": 2 * run_dependencies.max_steps + 5}
    if thread_id:
        config["configurable"] = {"thread_id": thread_id}
    state = await graph.ainvoke(graph_input, config, context=run_dependencies)

    if state.get("__interrupt__"):
        proposal = state["proposal"]
        return RunResult(
            status="waiting",
            steps=state["step"],
            cost=state["cost"],
            outcome=proposal["outcome"],
            reply=proposal["reply"],
            citations=proposal.get("citations", []),
            note=proposal.get("note", ""),
        )
    finished = state["finished"]
    if finished:
        result = RunResult(
            status="finished",
            steps=state["step"],
            cost=state["cost"],
            outcome=finished["outcome"],
            reply=finished.get("reply", ""),
            note=finished.get("note", ""),
            draft=finished.get("draft"),
            sent=finished.get("sent"),
            choice=finished.get("choice"),
            citations=finished.get("citations", []),
        )
    else:
        result = RunResult(
            status="error",
            steps=state["step"],
            cost=state["cost"],
            error="step limit reached",
        )
    append_trace(run_dependencies.trace_path, "run_end", result.__dict__)
    return result


async def start_agent_run(
    email: Email,
    model_client: ModelClient,
    mcp_session: Client,
    trace_path: Path,
    tool_context: ToolContext,
    graph,
    thread_id: str | None = None,
    max_steps: int = MAX_STEPS,
) -> RunResult:
    run_dependencies = await prepare_run_dependencies(
        model_client=model_client,
        mcp_session=mcp_session,
        trace_path=trace_path,
        tool_context=tool_context,
        max_steps=max_steps,
    )
    messages = build_initial_messages(
        email=email, ending=load_prompt(f"ending_{tool_context.mode}")
    )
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
    initial_state = {
        "messages": messages,
        "step": 0,
        "cost": 0.0,
        "response": None,
        "finished": None,
        "proposal": None,
        "retrieval": None,
        "retrieved_sources": [],
        "citations": [],
    }
    return await run_graph_until_pause_or_end(
        graph=graph,
        graph_input=initial_state,
        run_dependencies=run_dependencies,
        thread_id=thread_id,
    )


async def resume_agent_run(
    owner_decision: dict[str, str],
    model_client: ModelClient,
    mcp_session: Client,
    trace_path: Path,
    tool_context: ToolContext,
    graph,
    thread_id: str,
    max_steps: int = MAX_STEPS,
) -> RunResult:
    run_dependencies = await prepare_run_dependencies(
        model_client=model_client,
        mcp_session=mcp_session,
        trace_path=trace_path,
        tool_context=tool_context,
        max_steps=max_steps,
    )
    return await run_graph_until_pause_or_end(
        graph=graph,
        graph_input=Command(resume=owner_decision),
        run_dependencies=run_dependencies,
        thread_id=thread_id,
    )

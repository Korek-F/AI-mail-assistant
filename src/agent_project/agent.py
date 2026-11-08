from collections.abc import Callable
from dataclasses import dataclass
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from mcp import Client

from agent_project.graph import GRAPH, Deps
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


def tool_context(
    email: Email,
    mode: Mode,
    confirm: Callable[[EmailMessage], str] | None = None,
    mailer: Callable[[EmailMessage], str] | None = None,
) -> ToolContext:
    return ToolContext(
        sender=email.sender,
        subject=email.subject,
        name=email.path.stem,
        mode=mode,
        confirm=confirm,
        mailer=mailer,
    )


def build_messages(email: Email, ending: str) -> list[dict[str, Any]]:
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


async def run_agent(
    email: Email,
    client: ModelClient,
    session: Client,
    trace_path: Path,
    ctx: ToolContext,
    max_steps: int = MAX_STEPS,
    graph=GRAPH,
    thread_id: str | None = None,
) -> RunResult:
    mode = ctx.mode
    ending = load_prompt(f"ending_{mode}")
    nudge = NUDGE.format(ending=ending)
    messages = build_messages(email, ending)
    tools = await list_tool_schemas(session, mode)
    append_trace(
        trace_path,
        "run_start",
        {
            "email": email.path.name,
            "mode": mode,
            "max_steps": max_steps,
            "messages": messages,
            "tools": tools,
        },
    )
    deps = Deps(client, session, ctx, trace_path, tools, nudge, max_steps)
    config = {"recursion_limit": 2 * max_steps + 5}
    if thread_id:
        config["configurable"] = {"thread_id": thread_id}
    state = await graph.ainvoke(
        {
            "messages": messages,
            "step": 0,
            "cost": 0.0,
            "response": None,
            "finished": None,
        },
        config,
        context=deps,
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
        )
    else:
        result = RunResult(
            status="error",
            steps=state["step"],
            cost=state["cost"],
            error="step limit reached",
        )
    append_trace(trace_path, "run_end", result.__dict__)
    return result

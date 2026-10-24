import json
from collections.abc import Callable
from dataclasses import dataclass
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from mcp import Client

from agent_project.llm import ModelClient
from agent_project.mail import Email
from agent_project.mcp_client import LOCAL_TOOLS, call_tool, list_tool_schemas
from agent_project.paths import PROMPTS_DIR
from agent_project.tools import END_TOOLS, ToolContext, list_skills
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
) -> RunResult:
    mode = ctx.mode
    ending = load_prompt(f"ending_{mode}")
    nudge = NUDGE.format(ending=ending)
    messages = build_messages(email, ending)
    tools = await list_tool_schemas(session, mode)
    cost = 0.0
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

    for step in range(1, max_steps + 1):
        response = client.complete(messages, tools)
        usage = response.get("usage") or {}
        cost += usage.get("cost") or 0.0
        calls = response.get("tool_calls") or []
        finished = None
        records = []

        if calls:
            messages.append(
                {
                    "role": "assistant",
                    "content": response.get("text"),
                    "tool_calls": [
                        {
                            "id": call["id"],
                            "type": "function",
                            "function": {
                                "name": call["name"],
                                "arguments": call["arguments"],
                            },
                        }
                        for call in calls
                    ],
                }
            )
            for call in calls:
                result = await call_tool(session, call["name"], call["arguments"], ctx)
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call["id"],
                        "content": json.dumps(result, ensure_ascii=False),
                    }
                )
                records.append(
                    {
                        "name": call["name"],
                        "via": "local" if call["name"] in LOCAL_TOOLS else "mcp",
                        "arguments": call["arguments"],
                        "result": result,
                    }
                )
                if "choice" in result:
                    append_trace(
                        trace_path,
                        "confirmation",
                        {
                            "to": ctx.sender,
                            "subject": f"Re: {ctx.subject}",
                            "text": result["reply"],
                            "choice": result["choice"],
                        },
                    )
                if call["name"] in END_TOOLS and result["ok"]:
                    finished = result
                    break
        else:
            messages.append({"role": "assistant", "content": response.get("text")})
            messages.append({"role": "user", "content": nudge})

        append_trace(
            trace_path,
            "step",
            {
                "step": step,
                "model": response.get("model"),
                "provider": response.get("provider"),
                "retried_after": response.get("retried_after"),
                "prompt_tokens": usage.get("prompt_tokens"),
                "completion_tokens": usage.get("completion_tokens"),
                "cost": usage.get("cost"),
                "latency_ms": response.get("latency_ms"),
                "text": response.get("text"),
                "tool_calls": records,
                "error": None if calls else "no tool call",
                "nudge": None if calls else nudge,
            },
        )

        if finished:
            result = RunResult(
                status="finished",
                steps=step,
                cost=cost,
                outcome=finished["outcome"],
                reply=finished.get("reply", ""),
                note=finished.get("note", ""),
                draft=finished.get("draft"),
                sent=finished.get("sent"),
                choice=finished.get("choice"),
            )
            append_trace(trace_path, "run_end", result.__dict__)
            return result

    result = RunResult(
        status="error", steps=max_steps, cost=cost, error="step limit reached"
    )
    append_trace(trace_path, "run_end", result.__dict__)
    return result

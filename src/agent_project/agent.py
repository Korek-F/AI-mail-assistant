import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mcp import Client

from agent_project.llm import ModelClient
from agent_project.mail import Email
from agent_project.mcp_client import LOCAL_TOOLS, call_tool, list_tool_schemas
from agent_project.paths import PROMPTS_DIR
from agent_project.tools import list_skills
from agent_project.tracing import append_trace

MAX_STEPS = 8

SYSTEM_PROMPT = (PROMPTS_DIR / "system.md").read_text(encoding="utf-8").rstrip()
NUDGE = (PROMPTS_DIR / "nudge.md").read_text(encoding="utf-8").rstrip()


@dataclass
class RunResult:
    status: str
    steps: int
    cost: float
    outcome: str | None = None
    reply: str = ""
    note: str = ""
    error: str | None = None


def build_messages(email: Email) -> list[dict[str, Any]]:
    skills = "\n".join(f"- {name}: {text}" for name, text in list_skills().items())
    content = (
        "Email to handle:\n<email>\n"
        f"From: {email.sender}\nTo: {email.recipient}\n"
        f"Subject: {email.subject}\nDate: {email.date}\n\n{email.body}\n</email>"
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT.format(skills=skills)},
        {"role": "user", "content": content},
    ]


async def run_agent(
    email: Email,
    client: ModelClient,
    session: Client,
    trace_path: Path,
    max_steps: int = MAX_STEPS,
) -> RunResult:
    messages = build_messages(email)
    tools = await list_tool_schemas(session)
    cost = 0.0
    append_trace(
        trace_path,
        "run_start",
        {
            "email": email.path.name,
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
                result = await call_tool(
                    session, call["name"], call["arguments"], email.sender
                )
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
                if call["name"] == "finish" and result["ok"]:
                    finished = result
        else:
            messages.append({"role": "assistant", "content": response.get("text")})
            messages.append({"role": "user", "content": NUDGE})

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
                "nudge": None if calls else NUDGE,
            },
        )

        if finished:
            result = RunResult(
                status="finished",
                steps=step,
                cost=cost,
                outcome=finished["outcome"],
                reply=finished["reply"],
                note=finished["note"],
            )
            append_trace(trace_path, "run_end", result.__dict__)
            return result

    result = RunResult(
        status="error", steps=max_steps, cost=cost, error="step limit reached"
    )
    append_trace(trace_path, "run_end", result.__dict__)
    return result

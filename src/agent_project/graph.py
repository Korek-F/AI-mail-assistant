import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from mcp import Client

from agent_project.llm import ModelClient
from agent_project.mcp_client import LOCAL_TOOLS, call_tool
from agent_project.tools import END_TOOLS, ToolContext
from agent_project.tracing import append_trace


class AgentState(TypedDict):
    messages: list[dict[str, Any]]
    step: int
    cost: float
    response: dict[str, Any] | None
    finished: dict[str, Any] | None


@dataclass(frozen=True)
class Deps:
    client: ModelClient
    session: Client
    ctx: ToolContext
    trace_path: Path
    tools: list[dict[str, Any]]
    nudge: str
    max_steps: int


def trace_step(
    deps: Deps,
    step: int,
    response: dict[str, Any],
    records: list[dict[str, Any]],
    nudge: str | None,
) -> None:
    usage = response.get("usage") or {}
    append_trace(
        deps.trace_path,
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
            "error": "no tool call" if nudge else None,
            "nudge": nudge,
        },
    )


def agent(state: AgentState, runtime: Runtime[Deps]) -> dict[str, Any]:
    deps = runtime.context
    response = deps.client.complete(state["messages"], deps.tools)
    usage = response.get("usage") or {}
    step = state["step"] + 1
    messages = state["messages"]
    if not response.get("tool_calls"):
        messages = [
            *messages,
            {"role": "assistant", "content": response.get("text")},
            {"role": "user", "content": deps.nudge},
        ]
        trace_step(deps, step, response, [], deps.nudge)
    return { #TODO co wymusza taki format?
        "messages": messages,
        "step": step,
        "cost": state["cost"] + (usage.get("cost") or 0.0),
        "response": response,
    }


async def run_tools(state: AgentState, runtime: Runtime[Deps]) -> dict[str, Any]:
    deps = runtime.context
    ctx = deps.ctx
    response = state["response"]
    calls = response["tool_calls"]
    messages = [ #TODO czy to jest aktualizacja aktualnych messages?
        *state["messages"],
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
        },
    ]
    records = []
    finished = None
    for call in calls:
        result = await call_tool(deps.session, call["name"], call["arguments"], ctx) #TODO czym sa te zmienne?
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
                deps.trace_path,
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
    trace_step(deps, state["step"], response, records, None)
    return {"messages": messages, "finished": finished}


def after_agent(state: AgentState, runtime: Runtime[Deps]) -> str:
    if state["response"].get("tool_calls"):
        return "tools"
    return END if state["step"] >= runtime.context.max_steps else "agent"


def after_tools(state: AgentState, runtime: Runtime[Deps]) -> str:
    if state["finished"] or state["step"] >= runtime.context.max_steps:
        return END
    return "agent"


def build_graph():
    graph = StateGraph(AgentState, context_schema=Deps)
    graph.add_node("agent", agent)
    graph.add_node("tools", run_tools)
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", after_agent, ["tools", "agent", END])
    graph.add_conditional_edges("tools", after_tools, ["agent", END])
    return graph.compile()


GRAPH = build_graph()


if __name__ == "__main__":
    print(GRAPH.get_graph().draw_mermaid())

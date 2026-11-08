import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import interrupt
from mcp import Client

from agent_project.llm import ModelClient
from agent_project.mcp_client import LOCAL_TOOLS, call_tool
from agent_project.tools import END_TOOLS, ToolContext
from agent_project.tools.replies import apply_owner_decision
from agent_project.tracing import append_trace


class AgentState(TypedDict):
    messages: list[dict[str, Any]]
    step: int
    cost: float
    response: dict[str, Any] | None
    finished: dict[str, Any] | None
    proposal: dict[str, Any] | None


REVIEW_ACTIONS = {"send", "reject", "revise"}


@dataclass(frozen=True)
class RunDependencies:
    model_client: ModelClient
    mcp_session: Client
    tool_context: ToolContext
    trace_path: Path
    tool_schemas: list[dict[str, Any]]
    nudge: str
    max_steps: int


def write_step_trace(
    run_dependencies: RunDependencies,
    step: int,
    model_response: dict[str, Any],
    tool_records: list[dict[str, Any]],
    nudge: str | None,
) -> None:
    usage = model_response.get("usage") or {}
    append_trace(
        run_dependencies.trace_path,
        "step",
        {
            "step": step,
            "model": model_response.get("model"),
            "provider": model_response.get("provider"),
            "retried_after": model_response.get("retried_after"),
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
            "cost": usage.get("cost"),
            "latency_ms": model_response.get("latency_ms"),
            "text": model_response.get("text"),
            "tool_calls": tool_records,
            "error": "no tool call" if nudge else None,
            "nudge": nudge,
        },
    )


def call_model(state: AgentState, runtime: Runtime[RunDependencies]) -> dict[str, Any]:
    run_dependencies = runtime.context
    model_response = run_dependencies.model_client.complete(
        messages=state["messages"], tools=run_dependencies.tool_schemas
    )
    usage = model_response.get("usage") or {}
    step = state["step"] + 1
    messages = state["messages"]
    if not model_response.get("tool_calls"):
        messages = [
            *messages,
            {"role": "assistant", "content": model_response.get("text")},
            {"role": "user", "content": run_dependencies.nudge},
        ]
        write_step_trace(
            run_dependencies=run_dependencies,
            step=step,
            model_response=model_response,
            tool_records=[],
            nudge=run_dependencies.nudge,
        )
    return {
        "messages": messages,
        "step": step,
        "cost": state["cost"] + (usage.get("cost") or 0.0),
        "response": model_response,
    }


async def execute_tool_calls(
    state: AgentState, runtime: Runtime[RunDependencies]
) -> dict[str, Any]:
    run_dependencies = runtime.context
    model_response = state["response"]
    tool_calls = model_response["tool_calls"]
    assistant_message = {
        "role": "assistant",
        "content": model_response.get("text"),
        "tool_calls": [
            {
                "id": tool_call["id"],
                "type": "function",
                "function": {
                    "name": tool_call["name"],
                    "arguments": tool_call["arguments"],
                },
            }
            for tool_call in tool_calls
        ],
    }
    messages = [*state["messages"], assistant_message]
    tool_records = []
    finished = None
    proposal = None
    for index, tool_call in enumerate(tool_calls):
        tool_result = await call_tool(
            session=run_dependencies.mcp_session,
            name=tool_call["name"],
            arguments=tool_call["arguments"],
            ctx=run_dependencies.tool_context,
        )
        tool_records.append(
            {
                "name": tool_call["name"],
                "via": "local" if tool_call["name"] in LOCAL_TOOLS else "mcp",
                "arguments": tool_call["arguments"],
                "result": tool_result,
            }
        )
        if tool_call["name"] == "send_reply" and tool_result["ok"]:
            proposal = {**tool_result, "tool_call_id": tool_call["id"]}
        else:
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call["id"],
                    "content": json.dumps(tool_result, ensure_ascii=False),
                }
            )
        if tool_call["name"] in END_TOOLS and tool_result["ok"]:
            finished = None if proposal else tool_result
            assistant_message["tool_calls"] = assistant_message["tool_calls"][
                : index + 1
            ]
            break
    write_step_trace(
        run_dependencies=run_dependencies,
        step=state["step"],
        model_response=model_response,
        tool_records=tool_records,
        nudge=None,
    )
    return {"messages": messages, "finished": finished, "proposal": proposal}


def wait_for_owner_review(
    state: AgentState, runtime: Runtime[RunDependencies]
) -> dict[str, Any]:
    run_dependencies = runtime.context
    proposal = state["proposal"]
    owner_decision = interrupt(
        {"outcome": proposal["outcome"], "reply": proposal["reply"]}
    )
    action = owner_decision.get("action")
    feedback = (owner_decision.get("feedback") or "").strip()
    if action not in REVIEW_ACTIONS or (action == "revise" and not feedback):
        raise ValueError(f"Invalid review decision: {owner_decision!r}")
    append_trace(
        run_dependencies.trace_path,
        "review",
        {"action": action, "feedback": feedback or None, "text": proposal["reply"]},
    )
    if action == "revise":
        tool_result = {
            "ok": False,
            "code": "owner_feedback",
            "owner_feedback": feedback,
            "error": "The shop owner asked for changes. Propose a new reply.",
        }
    else:
        tool_result = apply_owner_decision(
            action=action,
            outcome=proposal["outcome"],
            reply_text=proposal["reply"],
            tool_context=run_dependencies.tool_context,
        )
    tool_message = {
        "role": "tool",
        "tool_call_id": proposal["tool_call_id"],
        "content": json.dumps(tool_result, ensure_ascii=False),
    }
    return {
        "messages": [*state["messages"], tool_message],
        "finished": None if action == "revise" else tool_result,
        "proposal": None,
    }


def route_after_model(state: AgentState, runtime: Runtime[RunDependencies]) -> str:
    if state["response"].get("tool_calls"):
        return "tools"
    return END if state["step"] >= runtime.context.max_steps else "agent"


def route_after_tools(state: AgentState, runtime: Runtime[RunDependencies]) -> str:
    if state["proposal"]:
        return "review"
    return route_after_review(state=state, runtime=runtime)


def route_after_review(state: AgentState, runtime: Runtime[RunDependencies]) -> str:
    if state["finished"] or state["step"] >= runtime.context.max_steps:
        return END
    return "agent"


def build_agent_graph(checkpointer=None):
    graph = StateGraph(AgentState, context_schema=RunDependencies)
    graph.add_node("agent", call_model)
    graph.add_node("tools", execute_tool_calls)
    graph.add_node("review", wait_for_owner_review)
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", route_after_model, ["tools", "agent", END])
    graph.add_conditional_edges("tools", route_after_tools, ["review", "agent", END])
    graph.add_conditional_edges("review", route_after_review, ["agent", END])
    return graph.compile(checkpointer=checkpointer)


AGENT_GRAPH = build_agent_graph()


if __name__ == "__main__":
    print(AGENT_GRAPH.get_graph().draw_mermaid())

import json
from pathlib import Path
from typing import Any

from langgraph.runtime import Runtime

from agent_project.graph.messages import (
    ModelReply,
    ToolCall,
    assistant_message,
    tool_message,
)
from agent_project.graph.state import AgentState, Proposal, Retrieval, RunDependencies
from agent_project.history.tracing import append_trace
from agent_project.knowledge.evidence import check_reply
from agent_project.mcp.client import LOCAL_TOOLS, call_tool
from agent_project.tools import END_TOOLS, ToolContext, validate_call
from agent_project.tools.base import error
from agent_project.tools.photo import inspect_photo


def write_step_trace(
    trace_path: Path, step: int, reply: ModelReply, tool_calls: list[dict[str, Any]], nudge: str | None = None
) -> None:
    """Append one model step with its tool calls to the JSONL trace."""
    append_trace(
        trace_path,
        "step",
        {
            "step": step,
            **reply.trace_fields(),
            "tool_calls": tool_calls,
            "error": "no tool call" if nudge else None,
            "nudge": nudge,
        },
    )


def call_model(state: AgentState, runtime: Runtime[RunDependencies]) -> AgentState:
    """Ask the model for the next action; nudge it when it answers without a tool."""
    deps = runtime.context
    reply = ModelReply.model_validate(deps.model_client.complete(messages=state["messages"], tools=deps.tool_schemas))
    state["step"] += 1
    state["cost"] += reply.cost
    state["response"] = reply
    if not reply.tool_calls:
        state["messages"] = [
            *state["messages"],
            {"role": "assistant", "content": reply.text},
            {"role": "user", "content": deps.nudge},
        ]
        write_step_trace(deps.trace_path, state["step"], reply, [], nudge=deps.nudge)
    return state


def citation_refused(state: AgentState) -> bool:
    return any(
        message["role"] == "tool" and '"missing_citation"' in message["content"]
        for message in state["messages"]
    )


def revised_texts(state: AgentState) -> set[str]:
    revised_ids = {
        message["tool_call_id"]
        for message in state["messages"]
        if message["role"] == "tool" and '"code": "owner_feedback"' in message["content"]
    }
    return {
        (json.loads(call["function"]["arguments"] or "{}").get("text") or "").strip()
        for message in state["messages"]
        for call in message.get("tool_calls") or []
        if call["id"] in revised_ids
    }


def blocked_call(call: ToolCall, state: AgentState, ctx: ToolContext) -> dict[str, Any] | None:
    """Return an error when code refuses this tool call, otherwise None."""
    if call.name == "search_knowledge" and state["retrieval"]:
        return error("not_allowed", "Only one search_knowledge call per step.")
    if call.name == "finish" and state.get("owner_feedback"):
        return error(
            "not_allowed",
            "The shop owner already reviewed this email. Write the reply they asked for with send_reply.",
        )
    args, _ = validate_call(call.name, call.arguments, ctx)
    if call.name == "send_reply" and args and args.text in revised_texts(state):
        return error(
            "unchanged_reply",
            "The shop owner asked for a change to this reply. Apply their feedback and write a new reply.",
        )
    if call.name == "finish" and args and args.outcome == "no_reply" and state.get("order_asked"):
        return error(
            "not_allowed",
            "The sender asked about an order, so do not end without a reply. "
            "Answer, ask for what is missing with needs_info, or escalate.",
        )
    if (
        args
        and getattr(args, "outcome", None) == "reply"
        and state.get("retrieved_sources")
        and not args.citations
        and not citation_refused(state)
    ):
        return error(
            "missing_citation",
            f"You found shop documents for this email. Call {call.name} again with the same outcome "
            "and text and add citations, for example "
            f'"citations": {json.dumps(list(dict.fromkeys(state["retrieved_sources"])))}. '
            "Keep only the sources your reply relies on.",
        )
    if call.name in END_TOOLS:
        return check_reply(call.arguments, state.get("retrieved_sources", []))
    return None


async def run_tool(call: ToolCall, state: AgentState, deps: RunDependencies) -> dict[str, Any]:
    """Run one tool call unless code blocks it, update the state and return its trace record."""
    result = blocked_call(call, state, deps.tool_context) or await call_tool(deps.mcp_session, call.name, call.arguments, deps.tool_context)
    if call.name == "inspect_photo" and result["ok"]:
        result, response = inspect_photo(deps.model_client, deps.attachment)
        if response:
            state["step"] += 1
            state["cost"] += ModelReply.model_validate(response).cost
    if call.name == "lookup_order" and (result.get("order") or result.get("code") == "not_found"):
        state["order_asked"] = True
    if not result["ok"] and state.get("owner_feedback"):
        result = {**result, "owner_feedback": state["owner_feedback"][-1]}
    return {
        "name": call.name,
        "via": "local" if call.name in LOCAL_TOOLS else "mcp",
        "arguments": call.arguments,
        "result": result,
    }


async def execute_tool_calls(state: AgentState, runtime: Runtime[RunDependencies]) -> AgentState:
    """Run the model's tool calls in order and route each result."""
    deps = runtime.context
    step = state["step"]
    reply = state["response"]
    assistant = assistant_message(reply)
    state["messages"] = [*state["messages"], assistant]
    state["finished"] = state["proposal"] = state["retrieval"] = None
    records = []
    for index, call in enumerate(reply.tool_calls):
        record = await run_tool(call, state, deps)
        records.append(record)
        result = record["result"]

        if result["ok"] and call.name == "search_knowledge":
            question = result["question"]
            state["retrieval"] = Retrieval(tool_call_id=call.id, question=question, query=question)
        elif result["ok"] and (
            call.name == "send_reply" or result.get("outcome") == "escalate"
        ):
            state["proposal"] = Proposal(tool_call_id=call.id, **result)
        else:
            state["messages"].append(tool_message(call.id, result))

        if result["ok"] and call.name in END_TOOLS:
            state["finished"] = None if state["proposal"] else result
            assistant["tool_calls"] = assistant["tool_calls"][: index + 1]
            break
    write_step_trace(deps.trace_path, step, reply, records)
    return state

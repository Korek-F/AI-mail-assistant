import json
from typing import Any

from langgraph.runtime import Runtime

from agent_project.graph.messages import assistant_message, tool_message, total_cost
from agent_project.graph.state import AgentState, RunDependencies
from agent_project.history.tracing import append_trace
from agent_project.knowledge.evidence import check_reply
from agent_project.mcp.client import LOCAL_TOOLS, call_tool
from agent_project.tools import END_TOOLS
from agent_project.tools.base import error
from agent_project.tools.photo import inspect_photo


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


CITING_TOOLS = ("send_reply", "save_draft", "finish")


def call_model(state: AgentState, runtime: Runtime[RunDependencies]) -> dict[str, Any]:
    run_dependencies = runtime.context
    model_response = run_dependencies.model_client.complete(
        messages=state["messages"], tools=run_dependencies.tool_schemas
    )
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
        "cost": total_cost(state=state, model_response=model_response),
        "response": model_response,
    }


def requested_outcome(tool_call: dict[str, Any]) -> str | None:
    try:
        return json.loads(tool_call["arguments"] or "{}").get("outcome")
    except (json.JSONDecodeError, AttributeError):
        return None


def confirmed_customer(messages: list[dict[str, Any]]) -> bool:
    return any(
        message["role"] == "tool" and "order" in json.loads(message["content"])
        for message in messages
    )


def blocked_call(
    tool_call: dict[str, Any],
    state: AgentState,
    messages: list[dict[str, Any]],
    search_pending: bool,
) -> dict[str, Any] | None:
    if tool_call["name"] == "search_knowledge" and search_pending:
        return error("not_allowed", "Only one search_knowledge call per step.")
    if tool_call["name"] == "finish" and state.get("owner_feedback"):
        return error(
            "not_allowed",
            "The shop owner already reviewed this email. Write the reply they asked "
            "for with send_reply.",
        )
    no_reply = requested_outcome(tool_call=tool_call) == "no_reply"
    if tool_call["name"] == "finish" and no_reply and confirmed_customer(messages):
        return error(
            "not_allowed",
            "The sender placed an order you looked up, so do not end without a "
            "reply. Answer, ask for what is missing with needs_info, or escalate.",
        )
    if tool_call["name"] in CITING_TOOLS:
        return check_reply(
            arguments=tool_call["arguments"],
            retrieved_sources=state.get("retrieved_sources", []),
        )
    return None


async def execute_tool_calls(
    state: AgentState, runtime: Runtime[RunDependencies]
) -> dict[str, Any]:
    run_dependencies = runtime.context
    model_response = state["response"]
    assistant = assistant_message(model_response=model_response)
    messages = [*state["messages"], assistant]
    tool_records = []
    update = {"finished": None, "proposal": None, "retrieval": None}
    for index, tool_call in enumerate(model_response["tool_calls"]):
        name = tool_call["name"]
        result = blocked_call(
            tool_call=tool_call,
            state=state,
            messages=messages,
            search_pending=bool(update["retrieval"]),
        ) or await call_tool(
            session=run_dependencies.mcp_session,
            name=name,
            arguments=tool_call["arguments"],
            ctx=run_dependencies.tool_context,
        )
        if name == "inspect_photo" and result["ok"]:
            result, photo_response = inspect_photo(
                model_client=run_dependencies.model_client,
                image=run_dependencies.attachment,
            )
            if photo_response:
                update["step"] = update.get("step", state["step"]) + 1
                update["cost"] = total_cost(
                    state={"cost": update.get("cost", state["cost"])},
                    model_response=photo_response,
                )
        tool_records.append(
            {
                "name": name,
                "via": "local" if name in LOCAL_TOOLS else "mcp",
                "arguments": tool_call["arguments"],
                "result": result,
            }
        )
        if not result["ok"]:
            messages.append(tool_message(tool_call_id=tool_call["id"], result=result))
            continue
        if name == "search_knowledge":
            update["retrieval"] = {
                "tool_call_id": tool_call["id"],
                "question": result["question"],
                "query": result["question"],
                "results": [],
                "attempts": [],
            }
            continue
        if name in CITING_TOOLS:
            update["citations"] = result.get("citations", [])
        escalated = (
            result.get("outcome") == "escalate"
            and run_dependencies.tool_context.mode == "confirm"
        )
        if name == "send_reply" or escalated:
            update["proposal"] = {
                "reply": "",
                **result,
                "tool_call_id": tool_call["id"],
            }
        else:
            messages.append(tool_message(tool_call_id=tool_call["id"], result=result))
        if name in END_TOOLS:
            update["finished"] = None if update["proposal"] else result
            assistant["tool_calls"] = assistant["tool_calls"][: index + 1]
            break
    write_step_trace(
        run_dependencies=run_dependencies,
        step=state["step"],
        model_response=model_response,
        tool_records=tool_records,
        nudge=None,
    )
    return {"messages": messages, **update}

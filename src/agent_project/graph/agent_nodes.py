import json
from typing import Any

from langgraph.runtime import Runtime

from agent_project.graph.state import AgentState, RunDependencies
from agent_project.mcp_client import LOCAL_TOOLS, call_tool
from agent_project.tools import END_TOOLS
from agent_project.tracing import append_trace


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
    retrieval = None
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
        if tool_call["name"] == "search_knowledge" and tool_result["ok"]:
            if retrieval:
                tool_result = {
                    "ok": False,
                    "code": "not_allowed",
                    "error": "Only one search_knowledge call per step.",
                }
                tool_records[-1]["result"] = tool_result
            else:
                retrieval = {
                    "tool_call_id": tool_call["id"],
                    "query": tool_result["question"],
                    "customer_question": tool_result["question"],
                    "queries": [],
                    "results": [],
                    "attempts": [],
                }
                continue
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
    return {
        "messages": messages,
        "finished": finished,
        "proposal": proposal,
        "retrieval": retrieval,
    }

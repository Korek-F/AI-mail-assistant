import json
from typing import Any

from langgraph.runtime import Runtime
from langgraph.types import interrupt

from agent_project.graph.state import AgentState, RunDependencies
from agent_project.tools.replies import apply_owner_decision
from agent_project.tracing import append_trace

REVIEW_ACTIONS = {"send", "reject", "revise"}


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

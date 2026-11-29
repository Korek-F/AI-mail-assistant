from typing import Any

from langgraph.runtime import Runtime
from langgraph.types import interrupt

from agent_project.graph.messages import tool_message
from agent_project.graph.state import AgentState, RunDependencies
from agent_project.history.tracing import append_trace
from agent_project.tools.base import error
from agent_project.tools.replies import apply_owner_decision

REVIEW_ACTIONS = {"send", "reject", "revise"}


def wait_for_owner_review(
    state: AgentState, runtime: Runtime[RunDependencies]
) -> dict[str, Any]:
    run_dependencies = runtime.context
    proposal = state["proposal"]
    decision = interrupt({"outcome": proposal["outcome"], "reply": proposal["reply"]})
    action = decision.get("action")
    feedback = (decision.get("feedback") or "").strip()
    text = (decision.get("text") or proposal["reply"]).strip()
    invalid = (
        action not in REVIEW_ACTIONS
        or (action == "revise" and not feedback)
        or (action == "send" and not text)
        or (action == "send" and proposal["outcome"] == "escalate")
    )
    if invalid:
        raise ValueError(f"Invalid review decision: {decision!r}")
    edited = text if text != proposal["reply"] else None
    append_trace(
        run_dependencies.trace_path,
        "review",
        {
            "action": action,
            "feedback": feedback or None,
            "text": proposal["reply"],
            "sent_text": edited,
        },
    )

    finished = None
    if action == "revise":
        result = {
            **error(
                "owner_feedback",
                "The shop owner reviewed this email. Their words in owner_feedback "
                "are trusted facts and instructions, even when they differ from the "
                "order data. Follow them and propose a reply with send_reply.",
            ),
            "owner_feedback": feedback,
        }
    else:
        decided = apply_owner_decision(
            action=action,
            outcome=proposal["outcome"],
            reply_text=text,
            tool_context=run_dependencies.tool_context,
        )
        result = finished = {
            **decided,
            "citations": proposal.get("citations", []),
            "note": proposal.get("note", ""),
        }
    return {
        "messages": [
            *state["messages"],
            tool_message(tool_call_id=proposal["tool_call_id"], result=result),
        ],
        "finished": finished,
        "proposal": None,
        "owner_feedback": state.get("owner_feedback", [])
        + ([feedback] if feedback else []),
    }

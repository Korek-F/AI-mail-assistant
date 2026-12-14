from typing import Any

from langgraph.runtime import Runtime
from langgraph.types import interrupt

from agent_project.graph.messages import tool_message
from agent_project.graph.state import AgentState, Proposal, RunDependencies
from agent_project.history.tracing import append_trace
from agent_project.tools.base import error
from agent_project.tools.replies import apply_owner_decision

REVIEW_ACTIONS = {"send", "reject", "revise"}
OWNER_FEEDBACK = (
    "The shop owner reviewed this email. Their words in owner_feedback are trusted "
    "facts and instructions, even when they differ from the order data. Follow them "
    "and propose a reply with send_reply."
)


def check_decision(decision: dict[str, Any], proposal: Proposal) -> tuple[str, str, str]:
    """Validate the owner's decision; return action, feedback and reply text."""
    action = decision.get("action")
    feedback = (decision.get("feedback") or "").strip()
    text = (decision.get("text") or proposal.reply).strip()
    if (
        action not in REVIEW_ACTIONS
        or (action == "revise" and not feedback)
        or (action == "send" and (not text or proposal.outcome == "escalate"))
    ):
        raise ValueError(f"Invalid review decision: {decision!r}")
    return action, feedback, text


def wait_for_owner_review(state: AgentState, runtime: Runtime[RunDependencies]) -> AgentState:
    """Pause for the owner, then send, reject or pass their feedback to the agent."""
    deps = runtime.context
    proposal = state["proposal"]
    decision = interrupt({"outcome": proposal.outcome, "reply": proposal.reply})
    action, feedback, text = check_decision(decision=decision, proposal=proposal)
    append_trace(
        deps.trace_path,
        "review",
        {
            "action": action,
            "feedback": feedback or None,
            "text": proposal.reply,
            "sent_text": text if text != proposal.reply else None,
        },
    )

    if action == "revise":
        state["finished"] = None
        state["owner_feedback"] = [*state.get("owner_feedback", []), feedback]
        result = {**error("owner_feedback", OWNER_FEEDBACK), "owner_feedback": feedback}
    else:
        decided = apply_owner_decision(
            action=action, outcome=proposal.outcome, reply_text=text, tool_context=deps.tool_context
        )
        result = state["finished"] = {**decided, "citations": proposal.citations, "note": proposal.note}
    state["messages"] = [*state["messages"], tool_message(proposal.tool_call_id, result)]
    state["proposal"] = None
    return state

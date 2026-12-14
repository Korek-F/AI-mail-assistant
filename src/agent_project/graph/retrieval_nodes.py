from langgraph.runtime import Runtime

from agent_project.graph.messages import ModelReply, tool_message
from agent_project.graph.state import AgentState, Retrieval, RunDependencies
from agent_project.history.tracing import append_trace
from agent_project.knowledge.evidence import (
    ASSESS_PROMPT,
    INVALID_VERDICT,
    apply_evidence_rules,
    parse_verdict,
)
from agent_project.knowledge.search import search_knowledge


def retrieve_knowledge(state: AgentState, runtime: Runtime[RunDependencies]) -> AgentState:
    """Search the shop documents with the current query."""
    retrieval = state["retrieval"]
    state["retrieval"] = retrieval.model_copy(update={"results": search_knowledge(query=retrieval.query)})
    return state


def evidence_messages(retrieval: Retrieval) -> list[dict[str, str]]:
    """Build the prompt asking whether the fragments answer the question."""
    fragments = "\n\n".join(f"[{r['source']}]\n{r['text']}" for r in retrieval.results)
    return [
        {"role": "system", "content": ASSESS_PROMPT},
        {
            "role": "user",
            "content": f"Customer question: {retrieval.question}\n"
            f"Search query: {retrieval.query}\n\nFragments:\n{fragments}",
        },
    ]


def assess_evidence(state: AgentState, runtime: Runtime[RunDependencies]) -> AgentState:
    """Judge the fragments, apply the search rules, then search again or answer."""
    deps = runtime.context
    retrieval = state["retrieval"]
    messages = evidence_messages(retrieval)
    for _ in range(2):
        reply = ModelReply.model_validate(deps.model_client.complete(messages=messages))
        state["cost"] += reply.cost
        model_verdict = parse_verdict(text=reply.text)
        if model_verdict.missing_info != INVALID_VERDICT:
            break
    queries = [*retrieval.queries, retrieval.query]
    verdict, override = apply_evidence_rules(verdict=model_verdict, previous_queries=queries)
    state["step"] += 1
    append_trace(
        deps.trace_path,
        "retrieval",
        {
            "step": state["step"],
            "query": retrieval.query,
            "sources": [f"{r['source']} ({r['score']:.2f})" for r in retrieval.results],
            "verdict": verdict.verdict,
            "missing_info": verdict.missing_info,
            "model_verdict": model_verdict.model_dump(),
            "override": override,
        },
    )

    if verdict.verdict == "retry":
        state["retrieval"] = retrieval.model_copy(update={"query": verdict.better_query.strip(), "queries": queries})
        return state

    result = {
        "ok": True,
        "verdict": verdict.verdict,
        "missing_info": verdict.missing_info,
        "queries": queries,
        "results": retrieval.results,
    }
    state["messages"] = [*state["messages"], tool_message(retrieval.tool_call_id, result)]
    state["retrieval"] = None
    if verdict.verdict == "complete":
        state["retrieved_sources"] = [*state.get("retrieved_sources", []), *(r["source"] for r in retrieval.results)]
    return state

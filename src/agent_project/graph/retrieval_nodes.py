from typing import Any

from langgraph.runtime import Runtime

from agent_project.graph.messages import tool_message, total_cost
from agent_project.graph.state import AgentState, RunDependencies
from agent_project.history.tracing import append_trace
from agent_project.knowledge.evidence import (
    ASSESS_PROMPT,
    INVALID_VERDICT,
    apply_evidence_rules,
    parse_verdict,
)
from agent_project.knowledge.search import search_knowledge


def retrieve_knowledge(
    state: AgentState, runtime: Runtime[RunDependencies]
) -> dict[str, Any]:
    retrieval = state["retrieval"]
    results = search_knowledge(query=retrieval["query"])
    return {"retrieval": {**retrieval, "results": results}}


def assess_evidence(
    state: AgentState, runtime: Runtime[RunDependencies]
) -> dict[str, Any]:
    run_dependencies = runtime.context
    retrieval = state["retrieval"]
    fragments = "\n\n".join(
        f"[{r['source']}]\n{r['text']}" for r in retrieval["results"]
    )
    messages = [
        {"role": "system", "content": ASSESS_PROMPT},
        {
            "role": "user",
            "content": f"Customer question: {retrieval['question']}\n"
            f"Search query: {retrieval['query']}\n\nFragments:\n{fragments}",
        },
    ]
    model_response = run_dependencies.model_client.complete(messages=messages)
    cost = total_cost(state=state, model_response=model_response)
    model_verdict = parse_verdict(text=model_response.get("text"))
    if model_verdict.missing_info == INVALID_VERDICT:
        model_response = run_dependencies.model_client.complete(messages=messages)
        cost = total_cost(state={"cost": cost}, model_response=model_response)
        model_verdict = parse_verdict(text=model_response.get("text"))
    searched = [a["query"] for a in retrieval["attempts"]] + [retrieval["query"]]
    verdict, override = apply_evidence_rules(
        verdict=model_verdict, previous_queries=searched
    )
    step = state["step"] + 1
    attempt = {
        "step": step,
        "query": retrieval["query"],
        "sources": [f"{r['source']} ({r['score']:.2f})" for r in retrieval["results"]],
        "verdict": verdict.verdict,
        "missing_info": verdict.missing_info,
        "model_verdict": model_verdict.model_dump(),
        "override": override,
    }
    append_trace(run_dependencies.trace_path, "retrieval", attempt)
    attempts = [*retrieval["attempts"], attempt]
    update = {
        "step": step,
        "cost": cost,
    }
    if verdict.verdict == "retry":
        query = verdict.better_query.strip()
        return {
            **update,
            "retrieval": {**retrieval, "query": query, "attempts": attempts},
        }

    complete = verdict.verdict == "complete"
    result = {
        "ok": True,
        "verdict": verdict.verdict,
        "missing_info": verdict.missing_info,
        "attempts": attempts,
        "results": retrieval["results"],
    }
    sources = [r["source"] for r in retrieval["results"]] if complete else []
    return {
        **update,
        "messages": [
            *state["messages"],
            tool_message(tool_call_id=retrieval["tool_call_id"], result=result),
        ],
        "retrieval": None,
        "retrieved_sources": state.get("retrieved_sources", []) + sources,
    }

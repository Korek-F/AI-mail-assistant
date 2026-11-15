import json
from typing import Any

from langgraph.runtime import Runtime

from agent_project.evidence import ASSESS_PROMPT, apply_evidence_rules, parse_verdict
from agent_project.graph.state import AgentState, RunDependencies
from agent_project.knowledge.search import search_knowledge
from agent_project.tracing import append_trace


def retrieve_knowledge(
    state: AgentState, runtime: Runtime[RunDependencies]
) -> dict[str, Any]:
    retrieval = state["retrieval"]
    return {
        "retrieval": {
            **retrieval,
            "queries": [*retrieval["queries"], retrieval["query"]],
            "results": search_knowledge(query=retrieval["query"]),
        }
    }


def assess_evidence(
    state: AgentState, runtime: Runtime[RunDependencies]
) -> dict[str, Any]:
    run_dependencies = runtime.context
    retrieval = state["retrieval"]
    fragments = "\n\n".join(
        f"[{result['source']}]\n{result['text']}" for result in retrieval["results"]
    )
    model_response = run_dependencies.model_client.complete(
        messages=[
            {"role": "system", "content": ASSESS_PROMPT},
            {
                "role": "user",
                "content": f"Customer question: {retrieval['customer_question']}\n"
                f"Search query: {retrieval['query']}\n\nFragments:\n{fragments}",
            },
        ]
    )
    model_verdict = parse_verdict(text=model_response.get("text"))
    verdict, override = apply_evidence_rules(
        verdict=model_verdict, previous_queries=retrieval["queries"]
    )
    append_trace(
        run_dependencies.trace_path,
        "retrieval",
        {
            "step": state["step"] + 1,
            "query": retrieval["query"],
            "customer_question": retrieval["customer_question"],
            "results": [
                {"source": r["source"], "score": r["score"]}
                for r in retrieval["results"]
            ],
            "model_verdict": model_verdict.model_dump(),
            "verdict": verdict.verdict,
            "override": override,
        },
    )
    attempts = [
        *retrieval["attempts"],
        {
            "query": retrieval["query"],
            "verdict": verdict.verdict,
            "missing_info": verdict.missing_info,
            "sources": [
                f"{r['source']} ({r['score']:.2f})" for r in retrieval["results"]
            ],
        },
    ]
    usage = model_response.get("usage") or {}
    update = {
        "step": state["step"] + 1,
        "cost": state["cost"] + (usage.get("cost") or 0.0),
    }
    if verdict.verdict == "retry":
        return {
            **update,
            "retrieval": {
                **retrieval,
                "query": verdict.better_query.strip(),
                "attempts": attempts,
            },
        }
    tool_result = {
        "ok": True,
        "verdict": verdict.verdict,
        "missing_info": verdict.missing_info,
        "attempts": attempts,
        "results": retrieval["results"],
    }
    tool_message = {
        "role": "tool",
        "tool_call_id": retrieval["tool_call_id"],
        "content": json.dumps(tool_result, ensure_ascii=False),
    }
    return {
        **update,
        "messages": [*state["messages"], tool_message],
        "retrieval": None,
    }

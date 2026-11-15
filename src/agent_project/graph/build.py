from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from agent_project.graph.agent_nodes import call_model, execute_tool_calls
from agent_project.graph.retrieval_nodes import assess_evidence, retrieve_knowledge
from agent_project.graph.review_node import wait_for_owner_review
from agent_project.graph.state import AgentState, RunDependencies


def route_after_model(state: AgentState, runtime: Runtime[RunDependencies]) -> str:
    if state["response"].get("tool_calls"):
        return "tools"
    return END if state["step"] >= runtime.context.max_steps else "agent"


def route_after_tools(state: AgentState, runtime: Runtime[RunDependencies]) -> str:
    if state["proposal"]:
        return "review"
    if state.get("retrieval") and not state["finished"]:
        return "retrieve"
    return route_after_review(state=state, runtime=runtime)


def route_after_assess(state: AgentState, runtime: Runtime[RunDependencies]) -> str:
    if state["step"] >= runtime.context.max_steps:
        return END
    return "retrieve" if state.get("retrieval") else "agent"


def route_after_review(state: AgentState, runtime: Runtime[RunDependencies]) -> str:
    if state["finished"] or state["step"] >= runtime.context.max_steps:
        return END
    return "agent"


def build_agent_graph(checkpointer=None):
    graph = StateGraph(AgentState, context_schema=RunDependencies)
    graph.add_node("agent", call_model)
    graph.add_node("tools", execute_tool_calls)
    graph.add_node("review", wait_for_owner_review)
    graph.add_node("retrieve", retrieve_knowledge)
    graph.add_node("assess", assess_evidence)
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", route_after_model, ["tools", "agent", END])
    graph.add_conditional_edges(
        "tools", route_after_tools, ["review", "retrieve", "agent", END]
    )
    graph.add_conditional_edges("review", route_after_review, ["agent", END])
    graph.add_edge("retrieve", "assess")
    graph.add_conditional_edges(
        "assess", route_after_assess, ["retrieve", "agent", END]
    )
    return graph.compile(checkpointer=checkpointer)


AGENT_GRAPH = build_agent_graph()

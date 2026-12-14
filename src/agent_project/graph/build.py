from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from agent_project.graph.agent_nodes import call_model, execute_tool_calls
from agent_project.graph.messages import ModelReply, ToolCall, Usage
from agent_project.graph.retrieval_nodes import assess_evidence, retrieve_knowledge
from agent_project.graph.review_node import wait_for_owner_review
from agent_project.graph.state import AgentState, Proposal, Retrieval, RunDependencies

STATE_MODELS = [ModelReply, ToolCall, Usage, Retrieval, Proposal]


def route_after_model(state: AgentState, runtime: Runtime[RunDependencies]) -> str:
    if state["response"].tool_calls:
        return "tools"
    return route(state=state, runtime=runtime)


def route(state: AgentState, runtime: Runtime[RunDependencies]) -> str:
    if state["proposal"]:
        return "review"
    if state["finished"] or state["step"] >= runtime.context.max_steps:
        return END
    if state.get("retrieval"):
        return "retrieve"
    return "agent"


def build_agent_graph(checkpointer=None):
    """Build the agent graph; the checkpointer may store the Pydantic models kept in state."""
    if checkpointer:
        checkpointer.serde = JsonPlusSerializer(allowed_msgpack_modules=[(m.__module__, m.__name__) for m in STATE_MODELS])
    graph = StateGraph(AgentState, context_schema=RunDependencies)
    graph.add_node("agent", call_model)
    graph.add_node("tools", execute_tool_calls)
    graph.add_node("review", wait_for_owner_review)
    graph.add_node("retrieve", retrieve_knowledge)
    graph.add_node("assess", assess_evidence)
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", route_after_model, ["tools", "agent", END])
    graph.add_conditional_edges("tools", route, ["review", "retrieve", "agent", END])
    graph.add_conditional_edges("review", route, ["agent", END])
    graph.add_edge("retrieve", "assess")
    graph.add_conditional_edges("assess", route, ["retrieve", "agent", END])
    return graph.compile(checkpointer=checkpointer)


AGENT_GRAPH = build_agent_graph()


from langgraph.graph import END, START, StateGraph

from app.agents.state import AgentState
from app.agents.nodes import (
    input_node,
    router_node,
    tool_node,
    gemini_node,
)


def route_decision(state: AgentState) -> str:
    if state.get("intent") == "tool":
        return "tool_node"

    return "gemini_node"


def build_nexora_graph():
    builder = StateGraph(AgentState)

    builder.add_node("input_node", input_node)
    builder.add_node("router_node", router_node)
    builder.add_node("tool_node", tool_node)
    builder.add_node("gemini_node", gemini_node)

    builder.add_edge(START, "input_node")
    builder.add_edge("input_node", "router_node")

    builder.add_conditional_edges(
        "router_node",
        route_decision,
        {
            "tool_node": "tool_node",
            "gemini_node": "gemini_node",
        },
    )

    builder.add_edge("tool_node", "gemini_node")
    builder.add_edge("gemini_node", END)

    return builder.compile()


nexora_agent = build_nexora_graph()

from typing import Any, Literal, TypedDict


class AgentState(TypedDict, total=False):
    user_id: int
    conversation_id: int | None

    message: str
    mode: Literal["DeepThink", "Quick Answer", "Balanced", "Research"]

    web_tools: bool
    history: list[dict[str, str]]

    intent: Literal["direct", "tool"]
    selected_tool: str | None
    tool_args: dict[str, Any]

    tool_calls: list[dict[str, Any]]
    tool_results: list[dict[str, Any]]

    iterations: int
    max_iterations: int

    final_response: str
    error: str | None
import json
from typing import Any

from pydantic import BaseModel


class ToolCall(BaseModel):
    """One tool call requested by the model."""

    id: str
    name: str
    arguments: str | None = None


class Usage(BaseModel):
    """Tokens and cost of one model call."""

    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    cost: float | None = None


class ModelReply(BaseModel):
    """A response from llm.py, validated where it enters the graph."""

    text: str | None = None
    tool_calls: list[ToolCall] = []
    model: str | None = None
    provider: str | None = None
    retried_after: str | None = None
    latency_ms: int | None = None
    usage: Usage = Usage()

    @property
    def cost(self) -> float:
        """Cost in USD, 0 when the provider did not report it."""
        return self.usage.cost or 0.0

    def trace_fields(self) -> dict[str, Any]:
        """Model, provider, text, tokens, cost and latency for the step trace."""
        fields = {"model", "provider", "retried_after", "latency_ms", "text"}
        return {**self.model_dump(include=fields), **self.usage.model_dump()}


def assistant_message(reply: ModelReply) -> dict[str, Any]:
    """The model's turn in the OpenAI chat format, with its tool calls."""
    return {
        "role": "assistant",
        "content": reply.text,
        "tool_calls": [
            {
                "id": call.id,
                "type": "function",
                "function": {"name": call.name, "arguments": call.arguments},
            }
            for call in reply.tool_calls
        ],
    }


def tool_message(tool_call_id: str, result: dict[str, Any]) -> dict[str, Any]:
    return {
        "role": "tool",
        "tool_call_id": tool_call_id,
        "content": json.dumps(result, ensure_ascii=False),
    }

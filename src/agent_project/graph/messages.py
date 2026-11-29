import json
from pathlib import Path
from typing import Any

from agent_project.llm import image_part


def assistant_message(model_response: dict[str, Any]) -> dict[str, Any]:
    return {
        "role": "assistant",
        "content": model_response.get("text"),
        "tool_calls": [
            {
                "id": call["id"],
                "type": "function",
                "function": {"name": call["name"], "arguments": call["arguments"]},
            }
            for call in model_response["tool_calls"]
        ],
    }


def tool_message(tool_call_id: str, result: dict[str, Any]) -> dict[str, Any]:
    return {
        "role": "tool",
        "tool_call_id": tool_call_id,
        "content": json.dumps(result, ensure_ascii=False),
    }


def with_image(
    messages: list[dict[str, Any]], image: Path | None
) -> list[dict[str, Any]]:
    if image is None:
        return messages
    email_message = messages[1]
    content = [{"type": "text", "text": email_message["content"]}, image_part(image)]
    return [messages[0], {**email_message, "content": content}, *messages[2:]]


def total_cost(state: dict[str, Any], model_response: dict[str, Any]) -> float:
    return state["cost"] + ((model_response.get("usage") or {}).get("cost") or 0.0)

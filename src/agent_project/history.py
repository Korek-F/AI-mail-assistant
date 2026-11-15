import json
from typing import Any

from pydantic import BaseModel


class ToolCallView(BaseModel):
    name: str
    arguments: dict[str, Any]
    result: dict[str, Any] | None = None

    @property
    def status(self) -> str:
        if self.result is None:
            return "running"
        if self.result.get("ok"):
            return "ok"
        return self.result.get("code") or "error"


class StepView(BaseModel):
    text: str | None = None
    tool_calls: list[ToolCallView] = []


def parse_json(text: str) -> dict[str, Any]:
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        return {"raw": text}
    return value if isinstance(value, dict) else {"value": value}


def build_history(messages: list[dict[str, Any]]) -> list[StepView]:
    results = {
        message["tool_call_id"]: parse_json(text=message["content"])
        for message in messages
        if message["role"] == "tool"
    }
    return [
        StepView(
            text=message.get("content"),
            tool_calls=[
                ToolCallView(
                    name=tool_call["function"]["name"],
                    arguments=parse_json(text=tool_call["function"]["arguments"]),
                    result=results.get(tool_call["id"]),
                )
                for tool_call in message.get("tool_calls", [])
            ],
        )
        for message in messages
        if message["role"] == "assistant"
    ]

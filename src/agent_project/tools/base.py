from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel


def error(code: str, message: str) -> dict[str, Any]:
    return {"ok": False, "code": code, "error": message}


@dataclass(frozen=True)
class ToolContext:
    sender: str
    subject: str
    name: str


@dataclass(frozen=True)
class Tool:
    description: str
    args_model: type[BaseModel]
    run: Callable[[Any, ToolContext], dict[str, Any]]

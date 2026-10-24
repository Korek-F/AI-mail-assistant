from collections.abc import Callable
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Any, Literal

from pydantic import BaseModel

Mode = Literal["auto", "confirm"]


def error(code: str, message: str) -> dict[str, Any]:
    return {"ok": False, "code": code, "error": message}


@dataclass(frozen=True)
class ToolContext:
    sender: str
    subject: str
    name: str
    mode: Mode = "auto"
    confirm: Callable[[EmailMessage], str] | None = None
    mailer: Callable[[EmailMessage], str] | None = None


@dataclass(frozen=True)
class Tool:
    description: str
    args_model: type[BaseModel]
    run: Callable[[Any, ToolContext], dict[str, Any]]

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel


@dataclass(frozen=True)
class Tool:
    description: str
    args_model: type[BaseModel]
    run: Callable[[Any, str], dict[str, Any]]

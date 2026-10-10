import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError, model_validator

ROOT = Path(__file__).resolve().parents[2]
ORDERS_PATH = ROOT / "data" / "orders.json"
SKILLS_DIR = ROOT / "skills"


class LookupOrderArgs(BaseModel):
    order_id: str = Field(
        pattern=r"^\d{4}$", description="Four-digit order number, e.g. 1042."
    )


class LoadSkillArgs(BaseModel):
    name: str = Field(
        pattern=r"^[a-z_]+$", description="Skill name from the list of skills."
    )


class FinishArgs(BaseModel):
    outcome: Literal["reply", "needs_info", "no_reply"] = Field(
        description=(
            "reply: the draft fully answers the email. "
            "needs_info: the shop owner must decide or add facts. "
            "no_reply: spam or an email that needs no answer."
        )
    )
    reply: str = Field(
        default="",
        max_length=3000,
        description="Reply draft to the customer. Empty only for no_reply.",
    )
    note: str = Field(
        max_length=1000, description="Short note for the shop owner who approves."
    )

    @model_validator(mode="after")
    def reply_required(self) -> "FinishArgs":
        if self.outcome != "no_reply" and not self.reply.strip():
            raise ValueError("reply is required unless outcome is no_reply")
        return self


def list_skills() -> dict[str, str]:
    skills = {}
    for path in sorted(SKILLS_DIR.glob("*.md")):
        lines = path.read_text(encoding="utf-8").splitlines()
        skills[path.stem] = lines[0].strip() if lines else ""
    return skills


def lookup_order(order_id: str, sender: str) -> dict[str, Any]:
    orders = json.loads(ORDERS_PATH.read_text(encoding="utf-8"))
    order = next((o for o in orders if o["order_id"] == order_id), None)
    if order is None:
        return {"ok": False, "error": f"Order {order_id} not found."}
    if order["customer_email"].lower() != sender.lower():
        return {
            "ok": False,
            "error": (
                f"Order {order_id} belongs to a different customer. "
                "Do not share any of its details."
            ),
        }
    return {"ok": True, "order": order}


def load_skill(name: str) -> dict[str, Any]:
    if name not in list_skills():
        return {"ok": False, "error": f"Unknown skill {name!r}."}
    text = (SKILLS_DIR / f"{name}.md").read_text(encoding="utf-8")
    return {"ok": True, "skill": name, "instructions": text}


@dataclass(frozen=True)
class Tool:
    description: str
    args_model: type[BaseModel]
    run: Callable[[Any, str], dict[str, Any]]


TOOLS = {
    "lookup_order": Tool(
        "Look up one order by its number. Returns status, items and shipping "
        "details only if the email sender placed the order.",
        LookupOrderArgs,
        lambda args, sender: lookup_order(args.order_id, sender),
    ),
    "load_skill": Tool(
        "Load the instructions of one skill before acting on its topic.",
        LoadSkillArgs,
        lambda args, sender: load_skill(args.name),
    ),
    "finish": Tool(
        "End the run with the outcome, the reply draft and a note for the owner.",
        FinishArgs,
        lambda args, sender: {"ok": True, **args.model_dump()},
    ),
}


def tool_schemas() -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": name,
                "description": tool.description,
                "parameters": tool.args_model.model_json_schema(),
            },
        }
        for name, tool in TOOLS.items()
    ]


def execute_tool(name: str, arguments: str, sender: str) -> dict[str, Any]:
    tool = TOOLS.get(name)
    if tool is None:
        return {"ok": False, "error": f"Unknown tool {name!r}. Use: {list(TOOLS)}."}
    try:
        raw = json.loads(arguments or "{}")
    except json.JSONDecodeError:
        return {"ok": False, "error": f"Arguments for {name} are not valid JSON."}
    try:
        args = tool.args_model.model_validate(raw)
    except ValidationError as error:
        problems = "; ".join(
            f"{'.'.join(map(str, e['loc'])) or 'arguments'}: {e['msg']}"
            for e in error.errors()
        )
        return {"ok": False, "error": f"Invalid arguments for {name}: {problems}"}
    return tool.run(args, sender)

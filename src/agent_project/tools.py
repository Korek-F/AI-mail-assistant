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

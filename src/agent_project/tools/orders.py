import json
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from agent_project.paths import ORDERS_PATH
from agent_project.tools.base import Tool, ToolContext, error


class LookupOrderArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_id: str = Field(
        pattern=r"^\d{4}$", description="Four-digit order number, e.g. 1042."
    )


def lookup_order(order_id: str, ctx: ToolContext) -> dict[str, Any]:
    orders = json.loads(ORDERS_PATH.read_text(encoding="utf-8"))
    order = next((o for o in orders if o["order_id"] == order_id), None)
    if order is None:
        return error("not_found", f"Order {order_id} not found.")
    if order["customer_email"].lower() != ctx.sender.lower():
        return error(
            "forbidden",
            f"Order {order_id} belongs to a different customer. "
            "Do not share any of its details. Reply that order details are "
            "shared only with the customer who placed the order.",
        )
    return {"ok": True, "order": order}


LOOKUP_ORDER = Tool(
    "Look up one order by its number. Returns status, items and shipping "
    "details only if the email sender placed the order.",
    LookupOrderArgs,
    lambda args, ctx: lookup_order(args.order_id, ctx),
)

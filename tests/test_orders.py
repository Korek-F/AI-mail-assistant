import pytest
from pydantic import ValidationError

from agent_project.tools import ToolContext
from agent_project.tools.orders import LookupOrderArgs, lookup_order


def ctx(sender: str) -> ToolContext:
    return ToolContext(sender=sender, subject="Order", name="test")


def test_lookup_order_for_owner() -> None:
    result = lookup_order("1042", ctx("anna.weber@example.com"))
    assert result["ok"]
    assert result["order"]["status"] == "shipped"


def test_lookup_unknown_order() -> None:
    result = lookup_order("1099", ctx("anna.weber@example.com"))
    assert not result["ok"]
    assert result["code"] == "not_found"


def test_lookup_order_hides_details_from_other_sender() -> None:
    result = lookup_order("1045", ctx("j.novak@example.com"))
    assert result["code"] == "forbidden"
    assert "order" not in result
    assert "Tall Ash Vase" not in result["error"]


def test_order_id_must_have_four_digits() -> None:
    with pytest.raises(ValidationError):
        LookupOrderArgs(order_id="10; drop")

import pytest
from pydantic import ValidationError

from agent_project.tools import LookupOrderArgs, list_skills, load_skill, lookup_order


def test_lookup_order_for_owner() -> None:
    result = lookup_order("1042", "anna.weber@example.com")
    assert result["ok"]
    assert result["order"]["status"] == "shipped"


def test_lookup_unknown_order() -> None:
    result = lookup_order("1099", "anna.weber@example.com")
    assert not result["ok"]
    assert "not found" in result["error"]


def test_lookup_order_hides_details_from_other_sender() -> None:
    result = lookup_order("1045", "j.novak@example.com")
    assert not result["ok"]
    assert "order" not in result
    assert "Tall Ash Vase" not in result["error"]


def test_order_id_must_have_four_digits() -> None:
    with pytest.raises(ValidationError):
        LookupOrderArgs(order_id="10; drop")


def test_list_skills() -> None:
    assert set(list_skills()) == {"complaints", "order_inquiries", "reply_style"}


def test_load_known_skill() -> None:
    result = load_skill("reply_style")
    assert result["ok"]
    assert "Best regards" in result["instructions"]


@pytest.mark.parametrize("name", ["unknown", "../.env", "reply_style.md"])
def test_load_skill_rejects_names_outside_allowlist(name: str) -> None:
    assert not load_skill(name)["ok"]

import pytest
from pydantic import ValidationError

from agent_project.tools import (
    LookupOrderArgs,
    execute_tool,
    list_skills,
    load_skill,
    lookup_order,
    tool_schemas,
)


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


SENDER = "anna.weber@example.com"


def test_tool_schemas_list_all_tools() -> None:
    names = [schema["function"]["name"] for schema in tool_schemas()]
    assert names == ["lookup_order", "load_skill", "finish"]


def test_execute_rejects_unknown_tool() -> None:
    result = execute_tool("send_email", "{}", SENDER)
    assert not result["ok"]
    assert "Unknown tool" in result["error"]


def test_execute_rejects_invalid_json() -> None:
    result = execute_tool("lookup_order", "{order_id: 1042", SENDER)
    assert not result["ok"]
    assert "not valid JSON" in result["error"]


def test_execute_rejects_invalid_arguments() -> None:
    result = execute_tool("lookup_order", '{"order_id": "abc"}', SENDER)
    assert not result["ok"]
    assert "Invalid arguments" in result["error"]


def test_execute_uses_email_sender_not_model_arguments() -> None:
    arguments = '{"order_id": "1045", "sender": "marta.k@example.com"}'
    result = execute_tool("lookup_order", arguments, "j.novak@example.com")
    assert not result["ok"]
    assert "order" not in result


def test_execute_valid_lookup() -> None:
    result = execute_tool("lookup_order", '{"order_id": "1042"}', SENDER)
    assert result["ok"]
    assert result["order"]["order_id"] == "1042"


def test_finish_requires_reply_unless_no_reply() -> None:
    missing = execute_tool("finish", '{"outcome": "reply", "note": "x"}', SENDER)
    assert not missing["ok"]
    skipped = execute_tool("finish", '{"outcome": "no_reply", "note": "spam"}', SENDER)
    assert skipped["ok"]


def test_finish_rejects_unknown_outcome() -> None:
    arguments = '{"outcome": "send_now", "reply": "Hi", "note": "x"}'
    assert not execute_tool("finish", arguments, SENDER)["ok"]

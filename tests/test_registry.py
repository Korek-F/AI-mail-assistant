import json

from agent_project.tools import ToolContext, execute_tool, tool_schemas

AUTO = ToolContext(
    sender="anna.weber@example.com",
    subject="Where is my order?",
    name="order_status",
    mode="auto",
)
CONFIRM = ToolContext(
    sender=AUTO.sender, subject=AUTO.subject, name=AUTO.name, mode="confirm"
)


def run(name: str, arguments: dict | str, ctx: ToolContext = CONFIRM) -> dict:
    raw = arguments if isinstance(arguments, str) else json.dumps(arguments)
    return execute_tool(name, raw, ctx)


def test_tool_schemas_per_mode() -> None:
    def names(mode):
        return [s["function"]["name"] for s in tool_schemas(mode)]

    assert names("auto") == [
        "lookup_order",
        "load_skill",
        "search_knowledge",
        "inspect_photo",
        "save_draft",
        "finish",
    ]
    assert names("confirm") == [
        "lookup_order",
        "load_skill",
        "search_knowledge",
        "inspect_photo",
        "send_reply",
        "finish",
    ]


def test_execute_rejects_unknown_tool() -> None:
    assert run("send_email", {})["code"] == "unknown_tool"


def test_execute_rejects_invalid_json() -> None:
    assert run("lookup_order", "{order_id: 1042")["code"] == "invalid_args"


def test_execute_rejects_invalid_arguments() -> None:
    assert run("lookup_order", {"order_id": "abc"})["code"] == "invalid_args"


def test_execute_rejects_extra_arguments() -> None:
    result = run("lookup_order", {"order_id": "1045", "sender": "marta.k@example.com"})
    assert result["code"] == "invalid_args"
    assert "order" not in result


def test_model_cannot_claim_confirmation() -> None:
    arguments = {"outcome": "reply", "text": "Hi", "confirmed": True}
    assert run("save_draft", arguments, AUTO)["code"] == "invalid_args"


def test_save_draft_not_allowed_in_confirm_mode() -> None:
    result = run("save_draft", {"outcome": "reply", "text": "Hi"})
    assert result["code"] == "not_allowed"


def test_execute_valid_lookup() -> None:
    result = run("lookup_order", {"order_id": "1042"})
    assert result["ok"]
    assert result["order"]["order_id"] == "1042"


def test_finish_only_for_no_reply() -> None:
    assert run("finish", {"outcome": "reply", "note": "x"})["code"] == "invalid_args"
    assert run("finish", {"outcome": "no_reply", "note": "spam"}, AUTO)["ok"]


def test_send_reply_not_allowed_in_auto_mode() -> None:
    result = run("send_reply", {"outcome": "reply", "text": "Hi"}, AUTO)
    assert result["code"] == "not_allowed"


def test_send_reply_rejects_claimed_confirmation() -> None:
    arguments = {"outcome": "reply", "text": "Hi", "confirmed": True}
    assert run("send_reply", arguments)["code"] == "invalid_args"

import pytest
from pydantic import ValidationError

from agent_project.tools import ToolContext
from agent_project.tools.drafts import ReplyArgs
from agent_project.tools.replies import (
    SHOP_ADDRESS,
    build_message,
    file_mailer,
    send_reply,
)

CTX = ToolContext(
    sender="anna.weber@example.com",
    subject="Where is my order?",
    name="order_status",
    mode="confirm",
)


def test_message_headers_come_from_context() -> None:
    message = build_message("Hello Anna.", CTX)
    assert message["From"] == SHOP_ADDRESS
    assert message["To"] == "anna.weber@example.com"
    assert message["Subject"] == "Re: Where is my order?"


def test_send_reply_without_user_is_not_allowed() -> None:
    assert send_reply("reply", "Hi", CTX)["code"] == "not_allowed"


def test_file_mailer_writes_eml(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("agent_project.tools.replies.SENT_DIR", tmp_path)
    name = file_mailer("order_status")(build_message("Hello Anna.", CTX))
    text = (tmp_path / name).read_text(encoding="utf-8")
    assert name.endswith("_order_status.eml")
    assert "To: anna.weber@example.com" in text
    assert "Hello Anna." in text


@pytest.mark.parametrize(
    "arguments",
    [
        {"outcome": "reply", "text": "Hi", "confirmed": True},
        {"outcome": "reply", "text": "Hi", "to": "other@example.com"},
        {"outcome": "no_reply", "text": "Hi"},
        {"outcome": "reply", "text": " "},
    ],
)
def test_send_reply_rejects_bad_arguments(arguments: dict) -> None:
    with pytest.raises(ValidationError):
        ReplyArgs.model_validate(arguments)

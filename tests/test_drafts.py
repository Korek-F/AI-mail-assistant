import pytest
from pydantic import ValidationError

from agent_project.tools import ToolContext
from agent_project.tools.drafts import ReplyArgs, save_draft

CTX = ToolContext(
    sender="anna.weber@example.com", subject="Where is my order?", name="order_status"
)


def test_save_draft_writes_headers_and_text(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("agent_project.tools.drafts.DRAFTS_DIR", tmp_path)
    result = save_draft("reply", "Hello Anna, it shipped.", CTX)

    assert result["ok"]
    assert result["draft"].endswith("_order_status.txt")
    text = (tmp_path / result["draft"]).read_text(encoding="utf-8")
    assert text == (
        "To: anna.weber@example.com\nSubject: Re: Where is my order?\n"
        "Outcome: reply\nEmail: order_status\nSources: -\n\nHello Anna, it shipped.\n"
    )


def test_save_draft_keeps_name_inside_drafts_dir(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("agent_project.tools.drafts.DRAFTS_DIR", tmp_path)
    ctx = ToolContext(sender=CTX.sender, subject=CTX.subject, name="../../evil")
    result = save_draft("reply", "Hi", ctx)
    assert (tmp_path / result["draft"]).is_file()


@pytest.mark.parametrize(
    "arguments",
    [
        {"outcome": "reply", "text": "   "},
        {"outcome": "no_reply", "text": "Hi"},
        {"outcome": "reply", "text": "Hi", "to": "other@example.com"},
    ],
)
def test_save_draft_rejects_bad_arguments(arguments: dict) -> None:
    with pytest.raises(ValidationError):
        ReplyArgs.model_validate(arguments)

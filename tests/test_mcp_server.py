import asyncio
import json
from typing import Any

from mcp import Client

from agent_project.mcp_client import call_tool
from agent_project.mcp_server import build_server
from agent_project.tools import ToolContext

CTX = ToolContext(
    sender="anna.weber@example.com",
    subject="Where is my order?",
    name="order_status",
    mode="auto",
)


def run(ctx: ToolContext, action: Any) -> Any:
    async def main() -> Any:
        async with Client(build_server(ctx)) as client:
            return await action(client)

    return asyncio.run(main())


def call(name: str, arguments: dict, ctx: ToolContext = CTX) -> dict:
    return run(ctx, lambda client: call_tool(client, name, json.dumps(arguments), ctx))


def test_lists_shared_tools() -> None:
    result = run(CTX, lambda client: client.list_tools())
    names = sorted(tool.name for tool in result.tools)
    assert names == ["load_skill", "lookup_order", "save_draft"]


def test_lookup_order_for_owner() -> None:
    result = call("lookup_order", {"order_id": "1042"})
    assert result["ok"]
    assert result["order"]["status"] == "shipped"


def test_lookup_order_uses_server_sender() -> None:
    ctx = ToolContext(sender="j.novak@example.com", subject="x", name="x")
    result = call("lookup_order", {"order_id": "1045"}, ctx)
    assert result["code"] == "forbidden"
    assert "order" not in result


def test_invalid_arguments_are_rejected() -> None:
    result = call("lookup_order", {"order_id": "abc"})
    assert result["code"] == "invalid_args"


def test_tool_exception_is_a_tool_failure(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(
        "agent_project.tools.orders.ORDERS_PATH", tmp_path / "missing.json"
    )
    result = call("lookup_order", {"order_id": "1042"})
    assert result == {
        "ok": False,
        "code": "tool_failed",
        "error": "Tool lookup_order failed. Do not retry it.",
    }


def test_unknown_tool_is_rejected() -> None:
    result = call("send_email", {})
    assert result["code"] == "unknown_tool"


def test_load_skill_rejects_path() -> None:
    assert not call("load_skill", {"name": "../.env"})["ok"]


def test_save_draft_over_mcp(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("agent_project.tools.drafts.DRAFTS_DIR", tmp_path)
    result = call("save_draft", {"outcome": "reply", "text": "Hello Anna."})
    assert result["ok"]
    assert (tmp_path / result["draft"]).is_file()


def test_save_draft_not_allowed_in_confirm_mode(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("agent_project.tools.drafts.DRAFTS_DIR", tmp_path)
    confirm = ToolContext(
        sender=CTX.sender, subject=CTX.subject, name=CTX.name, mode="confirm"
    )
    result = call("save_draft", {"outcome": "reply", "text": "Hi"}, confirm)
    assert result["code"] == "not_allowed"
    assert not list(tmp_path.iterdir())

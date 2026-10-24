import asyncio
import json
from typing import Any

from mcp import Client

from agent_project.mcp_client import call_tool
from agent_project.mcp_server import build_server

SENDER = "anna.weber@example.com"


def run(sender: str, action: Any) -> Any:
    async def main() -> Any:
        async with Client(build_server(sender)) as client:
            return await action(client)

    return asyncio.run(main())


def call(name: str, arguments: dict, sender: str = SENDER) -> dict:
    return run(
        sender, lambda client: call_tool(client, name, json.dumps(arguments), sender)
    )


def test_lists_shared_tools() -> None:
    result = run(SENDER, lambda client: client.list_tools())
    assert sorted(tool.name for tool in result.tools) == ["load_skill", "lookup_order"]


def test_lookup_order_for_owner() -> None:
    result = call("lookup_order", {"order_id": "1042"})
    assert result["ok"]
    assert result["order"]["status"] == "shipped"


def test_lookup_order_uses_server_sender() -> None:
    result = call("lookup_order", {"order_id": "1045"}, sender="j.novak@example.com")
    assert result["code"] == "forbidden"
    assert "order" not in result


def test_invalid_arguments_are_rejected() -> None:
    result = call("lookup_order", {"order_id": "abc"})
    assert not result["ok"]
    assert result["code"] == "invalid_args"


def test_unknown_tool_is_rejected() -> None:
    result = call("send_email", {})
    assert not result["ok"]
    assert result["code"] == "unknown_tool"


def test_load_skill_rejects_path() -> None:
    assert not call("load_skill", {"name": "../.env"})["ok"]

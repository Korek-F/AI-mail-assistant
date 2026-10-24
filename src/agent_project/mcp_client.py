import json
import sys
from typing import Any

from mcp import Client, StdioServerParameters

from agent_project.tools import execute_tool, tool_schemas

LOCAL_TOOLS = {"finish"}


def stdio_server(sender: str) -> Client:
    return Client(
        StdioServerParameters(
            command=sys.executable,
            args=["-m", "agent_project.mcp_server", "--sender", sender],
        )
    )


async def list_tool_schemas(session: Client) -> list[dict[str, Any]]:
    listed = await session.list_tools()
    remote = [
        {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description or "",
                "parameters": tool.input_schema,
            },
        }
        for tool in listed.tools
    ]
    local = [s for s in tool_schemas() if s["function"]["name"] in LOCAL_TOOLS]
    return remote + local


async def call_tool(
    session: Client, name: str, arguments: str, sender: str
) -> dict[str, Any]:
    if name in LOCAL_TOOLS:
        return execute_tool(name, arguments, sender)
    try:
        raw = json.loads(arguments or "{}")
    except json.JSONDecodeError:
        raw = None
    if not isinstance(raw, dict):
        return {"ok": False, "error": f"Arguments for {name} are not valid JSON."}
    result = await session.call_tool(name, raw)
    if result.is_error or result.structured_content is None:
        text = " ".join(getattr(part, "text", "") for part in result.content)
        return {"ok": False, "error": text or f"Tool {name} failed."}
    return result.structured_content

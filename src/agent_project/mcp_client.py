import json
import sys
from typing import Any

from mcp import Client, StdioServerParameters

from agent_project.tools import execute_tool, tool_schemas
from agent_project.tools.base import error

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
    remote = [tool.name for tool in (await session.list_tools()).tools]
    if name not in remote:
        names = remote + sorted(LOCAL_TOOLS)
        return error("unknown_tool", f"Unknown tool {name!r}. Use: {names}.")
    try:
        raw = json.loads(arguments or "{}")
    except json.JSONDecodeError:
        raw = None
    if not isinstance(raw, dict):
        return error("invalid_args", f"Arguments for {name} are not valid JSON.")
    result = await session.call_tool(name, raw)
    if result.is_error or result.structured_content is None:
        text = " ".join(getattr(part, "text", "") for part in result.content)
        return error("invalid_args", text or f"Invalid arguments for {name}.")
    return result.structured_content

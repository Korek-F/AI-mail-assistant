import sys
from typing import Any

from mcp import Client, StdioServerParameters

from agent_project.tools import (
    MODE_TOOLS,
    ToolContext,
    execute_tool,
    tool_schemas,
    validate_call,
)
from agent_project.tools.base import Mode, error

LOCAL_TOOLS = {"finish", "send_reply", "search_knowledge"}


def stdio_server(ctx: ToolContext) -> Client:
    return Client(
        StdioServerParameters(
            command=sys.executable,
            args=[
                "-m",
                "agent_project.mcp_server",
                "--sender",
                ctx.sender,
                "--subject",
                ctx.subject,
                "--name",
                ctx.name,
            ],
        )
    )


async def list_tool_schemas(session: Client, mode: Mode) -> list[dict[str, Any]]:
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
        if tool.name in MODE_TOOLS[mode]
    ]
    local = [s for s in tool_schemas(mode) if s["function"]["name"] in LOCAL_TOOLS]
    return remote + local


async def call_tool(
    session: Client, name: str, arguments: str, ctx: ToolContext
) -> dict[str, Any]:
    if name in LOCAL_TOOLS:
        return execute_tool(name, arguments, ctx)
    args, problem = validate_call(name, arguments, ctx)
    if problem:
        return problem
    result = await session.call_tool(name, args.model_dump())
    if result.is_error or result.structured_content is None:
        text = " ".join(getattr(part, "text", "") for part in result.content)
        return error("invalid_args", text or f"Tool {name} failed.")
    return result.structured_content

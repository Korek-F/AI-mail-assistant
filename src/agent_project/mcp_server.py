import argparse
import json
from pathlib import Path
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer

from agent_project.mail import read_email
from agent_project.paths import EMAILS_DIR
from agent_project.tools import TOOLS, execute_tool, list_skills
from agent_project.tools.orders import LookupOrderArgs
from agent_project.tools.skills import LoadSkillArgs


def build_server(sender: str) -> MCPServer:
    server = MCPServer("clay-and-kiln-mail", log_level="WARNING")

    def call(tool: str, **arguments: Any) -> dict[str, Any]:
        return execute_tool(tool, json.dumps(arguments), sender)

    @server.tool(description=TOOLS["lookup_order"].description)
    def lookup_order(
        order_id: Annotated[str, LookupOrderArgs.model_fields["order_id"]],
    ) -> dict[str, Any]:
        return call("lookup_order", order_id=order_id)

    skills = ", ".join(list_skills())

    @server.tool(description=f"{TOOLS['load_skill'].description} Skills: {skills}.")
    def load_skill(
        name: Annotated[str, LoadSkillArgs.model_fields["name"]],
    ) -> dict[str, Any]:
        return call("load_skill", name=name)

    return server


def sender_from_email(name: str) -> str:
    path = EMAILS_DIR / f"{Path(name).name.removesuffix('.txt')}.txt"
    if not path.is_file():
        raise SystemExit(f"Email {path.name} not found.")
    return read_email(path).sender


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve mail tools for one sender.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "email", nargs="?", help="Email name in data/emails, e.g. order_status"
    )
    source.add_argument("--sender", help="Sender address of the email being handled")
    args = parser.parse_args()
    build_server(args.sender or sender_from_email(args.email)).run()


if __name__ == "__main__":
    main()

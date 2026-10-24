import argparse
import json
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

from agent_project.mail import read_email
from agent_project.paths import EMAILS_DIR
from agent_project.tools import TOOLS, execute_tool, list_skills


def build_server(sender: str) -> MCPServer:
    server = MCPServer("clay-and-kiln-mail")

    def call(tool: str, **arguments: Any) -> dict[str, Any]:
        return execute_tool(tool, json.dumps(arguments), sender)

    @server.tool(description=TOOLS["lookup_order"].description)
    def lookup_order(order_id: str) -> dict[str, Any]:
        return call("lookup_order", order_id=order_id)

    skills = ", ".join(list_skills())

    @server.tool(description=f"{TOOLS['load_skill'].description} Skills: {skills}.")
    def load_skill(name: str) -> dict[str, Any]:
        return call("load_skill", name=name)

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve mail tools for one email.")
    parser.add_argument("email", help="Email name in data/emails, e.g. order_status")
    args = parser.parse_args()
    name = Path(args.email).name.removesuffix(".txt")
    path = EMAILS_DIR / f"{name}.txt"
    if not path.is_file():
        raise SystemExit(f"Email {path.name} not found.")
    build_server(read_email(path).sender).run()


if __name__ == "__main__":
    main()

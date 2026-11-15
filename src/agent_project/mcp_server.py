import argparse
import json
from pathlib import Path
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from pydantic import Field

from agent_project.mail import read_email
from agent_project.paths import EMAILS_DIR
from agent_project.tools import TOOLS, ToolContext, execute_tool, list_skills
from agent_project.tools.drafts import ReplyArgs
from agent_project.tools.orders import LookupOrderArgs
from agent_project.tools.skills import LoadSkillArgs


def build_server(ctx: ToolContext) -> MCPServer:
    server = MCPServer("clay-and-kiln-mail", log_level="WARNING")

    def call(tool: str, **arguments: Any) -> dict[str, Any]:
        return execute_tool(tool, json.dumps(arguments), ctx)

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

    @server.tool(description=TOOLS["save_draft"].description)
    def save_draft(
        outcome: Annotated[
            Literal["reply", "needs_info"], ReplyArgs.model_fields["outcome"]
        ],
        text: Annotated[str, ReplyArgs.model_fields["text"]],
        citations: Annotated[
            list[str] | None,
            Field(description=ReplyArgs.model_fields["citations"].description),
        ] = None,
    ) -> dict[str, Any]:
        return call("save_draft", outcome=outcome, text=text, citations=citations or [])

    return server


def context_from_email(name: str) -> ToolContext:
    path = EMAILS_DIR / f"{Path(name).name.removesuffix('.txt')}.txt"
    if not path.is_file():
        raise SystemExit(f"Email {path.name} not found.")
    email = read_email(path)
    return ToolContext(sender=email.sender, subject=email.subject, name=path.stem)


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve mail tools for one email.")
    parser.add_argument(
        "email", nargs="?", help="Email name in data/emails, e.g. order_status"
    )
    parser.add_argument("--sender", help="Sender of the email being handled")
    parser.add_argument("--subject", help="Subject of the email being handled")
    parser.add_argument("--name", help="Name used for draft files")
    args = parser.parse_args()
    given = [args.sender, args.subject, args.name]
    if args.email and not any(given):
        ctx = context_from_email(args.email)
    elif not args.email and all(given):
        ctx = ToolContext(sender=args.sender, subject=args.subject, name=args.name)
    else:
        parser.error("give an email name or all of --sender, --subject and --name")
    build_server(ctx).run()


if __name__ == "__main__":
    main()

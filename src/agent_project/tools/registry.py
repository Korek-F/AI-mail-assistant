import json
from typing import Any

from pydantic import BaseModel, ValidationError

from agent_project.tools.base import Mode, ToolContext, error
from agent_project.tools.drafts import SAVE_DRAFT
from agent_project.tools.finish import FINISH
from agent_project.tools.knowledge import SEARCH_KNOWLEDGE
from agent_project.tools.orders import LOOKUP_ORDER
from agent_project.tools.photo import INSPECT_PHOTO
from agent_project.tools.replies import SEND_REPLY
from agent_project.tools.skills import LOAD_SKILL

TOOLS = {
    "lookup_order": LOOKUP_ORDER,
    "load_skill": LOAD_SKILL,
    "search_knowledge": SEARCH_KNOWLEDGE,
    "inspect_photo": INSPECT_PHOTO,
    "save_draft": SAVE_DRAFT,
    "send_reply": SEND_REPLY,
    "finish": FINISH,
}

MODE_TOOLS: dict[Mode, set[str]] = {
    "auto": {
        "lookup_order",
        "load_skill",
        "search_knowledge",
        "inspect_photo",
        "save_draft",
        "finish",
    },
    "confirm": {
        "lookup_order",
        "load_skill",
        "search_knowledge",
        "inspect_photo",
        "send_reply",
        "finish",
    },
}

END_TOOLS = {"save_draft", "send_reply", "finish"}


def tool_schemas(mode: Mode) -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": name,
                "description": tool.description,
                "parameters": tool.args_model.model_json_schema(),
            },
        }
        for name, tool in TOOLS.items()
        if name in MODE_TOOLS[mode]
    ]


def validate_call(
    name: str, arguments: str, ctx: ToolContext
) -> tuple[BaseModel | None, dict[str, Any] | None]:
    tool = TOOLS.get(name)
    if tool is None:
        allowed = [n for n in TOOLS if n in MODE_TOOLS[ctx.mode]]
        return None, error("unknown_tool", f"Unknown tool {name!r}. Use: {allowed}.")
    if name not in MODE_TOOLS[ctx.mode]:
        return None, error(
            "not_allowed", f"Tool {name} is not allowed in {ctx.mode} mode."
        )
    try:
        raw = json.loads(arguments or "{}")
    except json.JSONDecodeError:
        return None, error("invalid_args", f"Arguments for {name} are not valid JSON.")
    try:
        return tool.args_model.model_validate(raw), None
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(map(str, e['loc'])) or 'arguments'}: {e['msg']}"
            for e in exc.errors()
        )
        return None, error("invalid_args", f"Invalid arguments for {name}: {problems}")


def execute_tool(name: str, arguments: str, ctx: ToolContext) -> dict[str, Any]:
    args, problem = validate_call(name, arguments, ctx)
    if problem:
        return problem
    return TOOLS[name].run(args, ctx)

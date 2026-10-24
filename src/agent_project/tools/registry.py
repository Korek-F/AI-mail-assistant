import json
from typing import Any

from pydantic import ValidationError

from agent_project.tools.base import error
from agent_project.tools.finish import FINISH
from agent_project.tools.orders import LOOKUP_ORDER
from agent_project.tools.skills import LOAD_SKILL

TOOLS = {
    "lookup_order": LOOKUP_ORDER,
    "load_skill": LOAD_SKILL,
    "finish": FINISH,
}


def tool_schemas() -> list[dict[str, Any]]:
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
    ]


def execute_tool(name: str, arguments: str, sender: str) -> dict[str, Any]:
    tool = TOOLS.get(name)
    if tool is None:
        return error("unknown_tool", f"Unknown tool {name!r}. Use: {list(TOOLS)}.")
    try:
        raw = json.loads(arguments or "{}")
    except json.JSONDecodeError:
        return error("invalid_args", f"Arguments for {name} are not valid JSON.")
    try:
        args = tool.args_model.model_validate(raw)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(map(str, e['loc'])) or 'arguments'}: {e['msg']}"
            for e in exc.errors()
        )
        return error("invalid_args", f"Invalid arguments for {name}: {problems}")
    return tool.run(args, sender)

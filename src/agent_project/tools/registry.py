import json
from typing import Any

from pydantic import ValidationError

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
        return {"ok": False, "error": f"Unknown tool {name!r}. Use: {list(TOOLS)}."}
    try:
        raw = json.loads(arguments or "{}")
    except json.JSONDecodeError:
        return {"ok": False, "error": f"Arguments for {name} are not valid JSON."}
    try:
        args = tool.args_model.model_validate(raw)
    except ValidationError as error:
        problems = "; ".join(
            f"{'.'.join(map(str, e['loc'])) or 'arguments'}: {e['msg']}"
            for e in error.errors()
        )
        return {"ok": False, "error": f"Invalid arguments for {name}: {problems}"}
    return tool.run(args, sender)

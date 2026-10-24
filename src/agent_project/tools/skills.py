from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from agent_project.paths import SKILLS_DIR
from agent_project.tools.base import Tool, error


class LoadSkillArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(
        pattern=r"^[a-z_]+$", description="Skill name from the list of skills."
    )


def list_skills() -> dict[str, str]:
    skills = {}
    for path in sorted(SKILLS_DIR.glob("*.md")):
        lines = path.read_text(encoding="utf-8").splitlines()
        skills[path.stem] = lines[0].strip() if lines else ""
    return skills


def load_skill(name: str) -> dict[str, Any]:
    if name not in list_skills():
        return error("not_found", f"Unknown skill {name!r}.")
    text = (SKILLS_DIR / f"{name}.md").read_text(encoding="utf-8")
    return {"ok": True, "skill": name, "instructions": text}


LOAD_SKILL = Tool(
    "Load the instructions of one skill before acting on its topic.",
    LoadSkillArgs,
    lambda args, ctx: load_skill(args.name),
)

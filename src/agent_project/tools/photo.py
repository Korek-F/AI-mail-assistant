from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from agent_project.llm import ModelClient, image_part
from agent_project.paths import PROMPTS_DIR
from agent_project.tools.base import Tool, error

PHOTO_PROMPT = (PROMPTS_DIR / "photo.md").read_text(encoding="utf-8").rstrip()


class InspectPhotoArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


def inspect_photo(
    model_client: ModelClient, image: Path | None
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    if image is None:
        return error("not_found", "No photo is attached to this email."), None
    response = model_client.complete(
        messages=[
            {"role": "system", "content": PHOTO_PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "Describe this photo."},
                    image_part(image),
                ],
            },
        ]
    )
    return {"ok": True, "description": response.get("text") or ""}, response


INSPECT_PHOTO = Tool(
    "Look at the photo attached to the email and describe what it shows and "
    "what looks wrong.",
    InspectPhotoArgs,
    lambda args, ctx: {"ok": True},
)

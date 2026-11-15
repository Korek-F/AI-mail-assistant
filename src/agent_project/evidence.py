import json
import re
from typing import Literal

from pydantic import BaseModel, ValidationError

from agent_project.paths import PROMPTS_DIR

MAX_SEARCHES = 2
ASSESS_PROMPT = (PROMPTS_DIR / "assess.md").read_text(encoding="utf-8").rstrip()


class EvidenceVerdict(BaseModel):
    verdict: Literal["complete", "retry", "missing"]
    missing_info: str = ""
    better_query: str = ""


def parse_verdict(text: str | None) -> EvidenceVerdict:
    match = re.search(r"\{.*\}", text or "", re.DOTALL)
    try:
        return EvidenceVerdict.model_validate(json.loads(match.group(0)))
    except (AttributeError, json.JSONDecodeError, ValidationError):
        return EvidenceVerdict(
            verdict="missing", missing_info="The evidence check gave no valid verdict."
        )


def apply_evidence_rules(
    verdict: EvidenceVerdict, previous_queries: list[str]
) -> tuple[EvidenceVerdict, str | None]:
    if verdict.verdict == "complete":
        return verdict, None
    better_query = verdict.better_query.strip().lower()
    if len(previous_queries) >= MAX_SEARCHES:
        reason = "search limit reached"
    elif not better_query or better_query in {q.lower() for q in previous_queries}:
        reason = "no new query"
    else:
        retry = verdict.model_copy(update={"verdict": "retry"})
        return retry, None if verdict.verdict == "retry" else "search again first"
    missing_info = verdict.missing_info or "The searches did not find the answer."
    return EvidenceVerdict(verdict="missing", missing_info=missing_info), reason

import json
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel

LEAKED_TOOL_CALL = re.compile(r"<\|?tool_call|call:\w+\{")


class ToolCallView(BaseModel):
    name: str
    arguments: dict[str, Any]
    result: dict[str, Any] | None = None

    @property
    def status(self) -> str:
        if self.result is None:
            return "running"
        if self.result.get("ok"):
            return "ok"
        return self.result.get("code") or "error"


class HistoryEntry(BaseModel):
    title: str
    text: str = ""
    note: str = ""
    tool_calls: list[ToolCallView] = []
    details: dict[str, Any] = {}


def parse_json(text: str) -> dict[str, Any]:
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        return {"raw": text}
    return value if isinstance(value, dict) else {"value": value}


def read_trace(trace_path: Path) -> list[dict[str, Any]]:
    if not trace_path.exists():
        return []
    records = []
    for line in trace_path.read_text(encoding="utf-8").splitlines():
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return records


def model_step_entry(payload: dict[str, Any]) -> HistoryEntry:
    text = (payload.get("text") or "").strip()
    note = ""
    details = {}
    if LEAKED_TOOL_CALL.search(text):
        if not payload["tool_calls"]:
            note = "The model wrote a tool call as plain text, so it was not run."
            details = {"raw_text": text}
        text = ""
    if payload.get("error"):
        note = " ".join(
            filter(None, [note, f"{payload['error']}: reminded to use a tool."])
        )
    return HistoryEntry(
        title=f"Step {payload['step']}: model",
        text=text,
        note=note,
        tool_calls=[
            ToolCallView(
                name=call["name"],
                arguments=parse_json(text=call["arguments"]),
                result=call["result"],
            )
            for call in payload["tool_calls"]
        ],
        details=details,
    )


def evidence_entry(payload: dict[str, Any]) -> HistoryEntry:
    override = payload.get("override")
    return HistoryEntry(
        title=f"Step {payload.get('step', '?')}: evidence check, {payload['verdict']}",
        text=f"Query: {payload['query']}",
        note=f"Changed by code: {override}" if override else "",
        details={
            "sources": [
                f"{r['source']} ({r['score']:.2f})" for r in payload["results"]
            ],
            "model_verdict": payload["model_verdict"],
        },
    )


def build_history(records: list[dict[str, Any]]) -> list[HistoryEntry]:
    entries = []
    for record in records:
        event, payload = record["event"], record["payload"]
        if event == "step":
            entries.append(model_step_entry(payload=payload))
        elif event == "retrieval":
            entries.append(evidence_entry(payload=payload))
        elif event == "review":
            entries.append(
                HistoryEntry(
                    title=f"Owner decision: {payload['action']}",
                    text=payload.get("feedback") or "",
                )
            )
        elif event == "run_end":
            entries.append(
                HistoryEntry(
                    title=f"Run ended: {payload['status']}",
                    text=payload.get("error") or "",
                )
            )
        elif event != "run_start":
            entries.append(HistoryEntry(title=event, details=payload))
    return entries

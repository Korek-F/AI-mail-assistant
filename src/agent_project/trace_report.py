import json
import textwrap
from pathlib import Path
from typing import Any

WIDTH = 130


def _wrap(text: Any) -> list[str]:
    lines = []
    for line in str(text).splitlines() or [""]:
        indent = " " * (len(line) - len(line.lstrip()))
        lines += textwrap.wrap(
            line,
            WIDTH,
            subsequent_indent=indent + "  ",
            break_on_hyphens=False,
        ) or [""]
    return lines


def _block(language: str, text: str) -> list[str]:
    return ["", f"```{language}", *_wrap(text), "```", ""]


def _pretty(value: Any) -> str:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return value
    return json.dumps(value, indent=2, ensure_ascii=False)


def _conversation(start: dict[str, Any], steps: list[dict[str, Any]]) -> list[str]:
    lines = ["## Conversation"]
    count = 0

    def entry(title: str, body: list[str]) -> None:
        nonlocal count
        count += 1
        lines.extend(["", f"### {count}. {title}", *body])

    for message in start.get("messages", []):
        entry(
            f"→ To model: {message['role']} prompt", _block("text", message["content"])
        )

    for step in steps:
        last = step is steps[-1]
        body = []
        if step.get("text"):
            body += _block("text", step["text"])
        for call in step["tool_calls"]:
            body += [
                "",
                f"Tool call `{call['name']}`:",
                *_block("json", _pretty(call["arguments"])),
            ]
        entry(f"← From model (step {step['step']})", body or ["", "(empty reply)", ""])

        suffix = " (run ended, not sent)" if last else ""
        for call in step["tool_calls"]:
            entry(
                f"→ To model: result of `{call['name']}`{suffix}",
                _block("json", _pretty(call["result"])),
            )
        if step.get("nudge"):
            entry(f"→ To model: user prompt{suffix}", _block("text", step["nudge"]))
    return lines


def _steps_table(steps: list[dict[str, Any]]) -> list[str]:
    header = [
        "Step",
        "Model",
        "Provider",
        "Tokens in",
        "Tokens out",
        "Cost USD",
        "Latency ms",
        "Error",
    ]
    lines = ["## Steps", "", _row(header), _row(["---"] * len(header))]
    for s in steps:
        cost = f"{s['cost'] or 0:.5f}"
        lines.append(
            _row(
                [
                    s["step"],
                    s["model"],
                    s["provider"],
                    s["prompt_tokens"],
                    s["completion_tokens"],
                    cost,
                    s["latency_ms"],
                    s["error"] or "",
                ]
            )
        )
    return lines


def _row(cells: list[Any]) -> str:
    return "| " + " | ".join(str(cell) for cell in cells) + " |"


def _tools(start: dict[str, Any]) -> list[str]:
    lines = ["## Tools", ""]
    for tool in start.get("tools", []):
        function = tool["function"]
        lines.append(f"- `{function['name']}`: {function['description']}")
    return lines


def _result(end: dict[str, Any]) -> list[str]:
    lines = [
        "## Result",
        "",
        f"- Status: {end['status']}",
        f"- Steps: {end['steps']}",
        f"- Total cost: ${end['cost']:.5f}",
    ]
    if end.get("error"):
        lines.append(f"- Error: {end['error']}")
    if end.get("outcome"):
        for key in ("choice", "draft", "sent"):
            if end.get(key):
                lines.append(f"- {key.capitalize()}: {end[key]}")
        lines += [
            f"- Outcome: {end['outcome']}",
            "",
            "### Note",
            "",
            end["note"],
            "",
            "### Reply",
            *_block("text", end["reply"] or "(no reply)"),
        ]
    return lines


def _owner_reviews(reviews: list[dict[str, Any]]) -> list[str]:
    lines = ["## Owner reviews", ""]
    for number, review in enumerate(reviews, 1):
        feedback = f": {review['feedback']}" if review.get("feedback") else ""
        lines.append(f"{number}. {review['action']}{feedback}")
    return lines


def write_markdown_trace(trace_path: Path) -> Path:
    records = [
        json.loads(line) for line in trace_path.read_text(encoding="utf-8").splitlines()
    ]
    start = next(r for r in records if r["event"] == "run_start")
    steps = [r["payload"] for r in records if r["event"] == "step"]
    end = next((r["payload"] for r in records if r["event"] == "run_end"), None)
    reviews = [r["payload"] for r in records if r["event"] == "review"]

    lines = [
        f"# Trace: {start['payload']['email']}",
        "",
        f"- Started: {start['timestamp']}",
        f"- Max steps: {start['payload']['max_steps']}",
        "",
        *_conversation(start["payload"], steps),
        "",
        *_steps_table(steps),
        "",
        *_tools(start["payload"]),
        "",
        *(_owner_reviews(reviews) + [""] if reviews else []),
        *(_result(end) if end else []),
    ]

    output, in_code = [], False
    for line in lines:
        if line.startswith("```"):
            in_code = not in_code
            output.append(line)
        elif in_code:
            output.append(line)
        elif line or (output and output[-1]):
            output += _wrap(line)

    report_path = trace_path.with_suffix(".md")
    report_path.write_text("\n".join(output).rstrip() + "\n", encoding="utf-8")
    return report_path

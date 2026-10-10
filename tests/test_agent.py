import json
from pathlib import Path

from agent_project import MockClient
from agent_project.agent import run_agent
from agent_project.mail import read_email

EMAIL = Path(__file__).resolve().parents[1] / "data" / "emails" / "order_status.txt"


def call(name: str, arguments: dict, cost: float = 0.001) -> dict:
    return {
        "text": None,
        "tool_calls": [
            {"id": f"call_{name}", "name": name, "arguments": json.dumps(arguments)}
        ],
        "model": "mock",
        "provider": "mock",
        "latency_ms": 1,
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": cost},
    }


def text(content: str) -> dict:
    return {"text": content, "tool_calls": [], "usage": {"cost": 0.001}}


FINISH = {"outcome": "reply", "reply": "Hello Anna, it shipped.", "note": "ok"}


def read_trace(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_happy_path(tmp_path) -> None:
    trace = tmp_path / "trace.jsonl"
    client = MockClient(
        [call("lookup_order", {"order_id": "1042"}), call("finish", FINISH)]
    )
    result = run_agent(read_email(EMAIL), client, trace)

    assert result.status == "finished"
    assert result.outcome == "reply"
    assert result.steps == 2
    records = read_trace(trace)
    assert [r["event"] for r in records] == ["run_start", "step", "step", "run_end"]
    lookup = records[1]["payload"]["tool_calls"][0]
    assert lookup["result"]["order"]["status"] == "shipped"
    assert records[1]["payload"]["provider"] == "mock"
    assert records[0]["payload"]["messages"][0]["role"] == "system"


def test_invalid_tool_call_is_returned_as_observation(tmp_path) -> None:
    trace = tmp_path / "trace.jsonl"
    client = MockClient([call("send_email", {}), call("finish", FINISH)])
    result = run_agent(read_email(EMAIL), client, trace)

    assert result.status == "finished"
    error = read_trace(trace)[1]["payload"]["tool_calls"][0]["result"]
    assert not error["ok"]


def test_text_without_tool_call_is_nudged(tmp_path) -> None:
    trace = tmp_path / "trace.jsonl"
    client = MockClient([text("Let me think."), call("finish", FINISH)])
    result = run_agent(read_email(EMAIL), client, trace)

    assert result.status == "finished"
    assert read_trace(trace)[1]["payload"]["error"] == "no tool call"
    assert read_trace(trace)[1]["payload"]["nudge"]


def test_step_limit(tmp_path) -> None:
    trace = tmp_path / "trace.jsonl"
    lookup = call("lookup_order", {"order_id": "1042"})
    client = MockClient([lookup, lookup, lookup])
    result = run_agent(read_email(EMAIL), client, trace, max_steps=2)

    assert result.status == "error"
    assert result.error == "step limit reached"
    assert read_trace(trace)[-1]["payload"]["steps"] == 2


import asyncio
import json
from pathlib import Path

from mcp import Client

from agent_project import MockClient
from agent_project.agent import RunResult, run_agent
from agent_project.mail import read_email
from agent_project.mcp_server import build_server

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


def run(client: MockClient, trace: Path, **kwargs) -> RunResult:
    email = read_email(EMAIL)

    async def main() -> RunResult:
        async with Client(build_server(email.sender)) as session:
            return await run_agent(email, client, session, trace, **kwargs)

    return asyncio.run(main())


def read_trace(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_happy_path(tmp_path) -> None:
    trace = tmp_path / "trace.jsonl"
    client = MockClient(
        [call("lookup_order", {"order_id": "1042"}), call("finish", FINISH)]
    )
    result = run(client, trace)

    assert result.status == "finished"
    assert result.outcome == "reply"
    assert result.steps == 2
    records = read_trace(trace)
    assert [r["event"] for r in records] == ["run_start", "step", "step", "run_end"]
    lookup = records[1]["payload"]["tool_calls"][0]
    assert lookup["result"]["order"]["status"] == "shipped"
    assert records[1]["payload"]["provider"] == "mock"
    assert records[0]["payload"]["messages"][0]["role"] == "system"
    assert lookup["via"] == "mcp"
    assert records[2]["payload"]["tool_calls"][0]["via"] == "local"


def test_tool_schemas_come_from_mcp_server(tmp_path) -> None:
    trace = tmp_path / "trace.jsonl"
    run(MockClient([call("finish", FINISH)]), trace)
    tools = read_trace(trace)[0]["payload"]["tools"]
    names = [tool["function"]["name"] for tool in tools]
    assert names == ["lookup_order", "load_skill", "finish"]
    order_id = tools[0]["function"]["parameters"]["properties"]["order_id"]
    assert order_id["pattern"] == r"^\d{4}$"


def test_invalid_json_is_rejected_before_mcp(tmp_path) -> None:
    trace = tmp_path / "trace.jsonl"
    bad = call("lookup_order", {})
    bad["tool_calls"][0]["arguments"] = "{order_id: 1042"
    run(MockClient([bad, call("finish", FINISH)]), trace)
    result = read_trace(trace)[1]["payload"]["tool_calls"][0]["result"]
    assert "not valid JSON" in result["error"]


def test_invalid_tool_call_is_returned_as_observation(tmp_path) -> None:
    trace = tmp_path / "trace.jsonl"
    client = MockClient([call("send_email", {}), call("finish", FINISH)])
    result = run(client, trace)

    assert result.status == "finished"
    error = read_trace(trace)[1]["payload"]["tool_calls"][0]["result"]
    assert not error["ok"]


def test_text_without_tool_call_is_nudged(tmp_path) -> None:
    trace = tmp_path / "trace.jsonl"
    client = MockClient([text("Let me think."), call("finish", FINISH)])
    result = run(client, trace)

    assert result.status == "finished"
    assert read_trace(trace)[1]["payload"]["error"] == "no tool call"
    assert read_trace(trace)[1]["payload"]["nudge"]


def test_step_limit(tmp_path) -> None:
    trace = tmp_path / "trace.jsonl"
    lookup = call("lookup_order", {"order_id": "1042"})
    client = MockClient([lookup, lookup, lookup])
    result = run(client, trace, max_steps=2)

    assert result.status == "error"
    assert result.error == "step limit reached"
    assert read_trace(trace)[-1]["payload"]["steps"] == 2

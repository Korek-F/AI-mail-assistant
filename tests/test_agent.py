import asyncio
import json
from email.message import EmailMessage
from pathlib import Path

import pytest
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from mcp import Client

from agent_project import MockClient
from agent_project.agent import RunResult, run_agent, tool_context
from agent_project.graph import build_graph
from agent_project.mail import read_email
from agent_project.mcp_server import build_server

EMAIL = Path(__file__).resolve().parents[1] / "data" / "emails" / "order_status.txt"

LOOKUP = {"order_id": "1042"}
REPLY = {"outcome": "reply", "text": "Hello Anna, it shipped."}
NO_REPLY = {"outcome": "no_reply", "note": "spam"}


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


class FakeUser:
    def __init__(self, choice: str) -> None:
        self.choice = choice
        self.shown: list[EmailMessage] = []
        self.sent: list[EmailMessage] = []

    def confirm(self, message: EmailMessage) -> str:
        self.shown.append(message)
        return self.choice

    def mailer(self, message: EmailMessage) -> str:
        self.sent.append(message)
        return "sent.eml"


@pytest.fixture(autouse=True)
def drafts_dir(tmp_path, monkeypatch) -> Path:
    path = tmp_path / "drafts"
    monkeypatch.setattr("agent_project.tools.drafts.DRAFTS_DIR", path)
    return path


def run(
    responses: list[dict],
    trace: Path,
    mode: str = "confirm",
    user: FakeUser | None = None,
    **kwargs,
) -> RunResult:
    email = read_email(EMAIL)
    user = user or FakeUser("reject")

    async def main() -> RunResult:
        async with Client(build_server(tool_context(email, "auto"))) as session:
            ctx = tool_context(email, mode, user.confirm, user.mailer)
            return await run_agent(
                email, MockClient(responses), session, trace, ctx, **kwargs
            )

    return asyncio.run(main())


def read_trace(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def tool_names(trace: Path) -> list[str]:
    return [t["function"]["name"] for t in read_trace(trace)[0]["payload"]["tools"]]


def test_confirm_send(tmp_path) -> None:
    trace = tmp_path / "trace.jsonl"
    user = FakeUser("send")
    result = run(
        [call("lookup_order", LOOKUP), call("send_reply", REPLY)], trace, user=user
    )

    assert result.status == "finished"
    assert result.choice == "send"
    assert result.sent == "sent.eml"
    message = user.sent[0]
    assert message["To"] == "anna.weber@example.com"
    assert message["Subject"].startswith("Re: ")
    assert message.get_content().strip() == REPLY["text"]
    records = read_trace(trace)
    events = [r["event"] for r in records]
    assert events == ["run_start", "step", "confirmation", "step", "run_end"]
    assert records[2]["payload"]["choice"] == "send"
    assert records[1]["payload"]["tool_calls"][0]["via"] == "mcp"
    assert records[3]["payload"]["tool_calls"][0]["via"] == "local"


def test_confirm_save_draft(tmp_path, drafts_dir) -> None:
    trace = tmp_path / "trace.jsonl"
    user = FakeUser("draft")
    result = run([call("send_reply", REPLY)], trace, user=user)

    assert result.choice == "draft"
    assert (drafts_dir / result.draft).is_file()
    assert not user.sent


def test_confirm_reject_writes_nothing(tmp_path, drafts_dir) -> None:
    trace = tmp_path / "trace.jsonl"
    user = FakeUser("reject")
    result = run([call("send_reply", REPLY)], trace, user=user)

    assert result.status == "finished"
    assert result.choice == "reject"
    assert not user.sent
    assert not drafts_dir.exists()


def test_only_one_reply_per_run(tmp_path) -> None:
    trace = tmp_path / "trace.jsonl"
    user = FakeUser("send")
    twice = call("send_reply", REPLY)
    twice["tool_calls"].append({**twice["tool_calls"][0], "id": "call_2"})
    run([twice], trace, user=user)

    assert len(user.shown) == 1
    assert len(user.sent) == 1


def test_tool_schemas_per_mode(tmp_path) -> None:
    confirm = tmp_path / "confirm.jsonl"
    run([call("finish", NO_REPLY)], confirm)
    assert tool_names(confirm) == ["lookup_order", "load_skill", "send_reply", "finish"]

    auto = tmp_path / "auto.jsonl"
    run([call("finish", NO_REPLY)], auto, mode="auto")
    assert tool_names(auto) == ["lookup_order", "load_skill", "save_draft", "finish"]

    order_id = read_trace(auto)[0]["payload"]["tools"][0]["function"]["parameters"]
    assert order_id["properties"]["order_id"]["pattern"] == r"^\d{4}$"


def test_auto_mode_saves_draft_and_ends(tmp_path, drafts_dir) -> None:
    trace = tmp_path / "trace.jsonl"
    responses = [call("lookup_order", LOOKUP), call("save_draft", REPLY)]
    result = run(responses, trace, mode="auto")

    assert result.status == "finished"
    assert result.outcome == "reply"
    assert result.reply == REPLY["text"]
    assert (drafts_dir / result.draft).is_file()
    assert read_trace(trace)[2]["payload"]["tool_calls"][0]["via"] == "mcp"


def test_auto_mode_rejects_send_reply_and_agent_changes_plan(tmp_path) -> None:
    trace = tmp_path / "trace.jsonl"
    user = FakeUser("send")
    responses = [call("send_reply", REPLY), call("save_draft", REPLY)]
    result = run(responses, trace, mode="auto", user=user)

    first = read_trace(trace)[1]["payload"]["tool_calls"][0]["result"]
    assert first["code"] == "not_allowed"
    assert not user.shown
    assert result.draft


def test_confirm_mode_rejects_save_draft(tmp_path, drafts_dir) -> None:
    trace = tmp_path / "trace.jsonl"
    run([call("save_draft", REPLY), call("finish", NO_REPLY)], trace)

    rejected = read_trace(trace)[1]["payload"]["tool_calls"][0]["result"]
    assert rejected["code"] == "not_allowed"
    assert not drafts_dir.exists()


def test_finish_with_reply_is_rejected(tmp_path) -> None:
    trace = tmp_path / "trace.jsonl"
    bad = {"outcome": "reply", "note": "x"}
    result = run([call("finish", bad), call("finish", NO_REPLY)], trace)

    first = read_trace(trace)[1]["payload"]["tool_calls"][0]["result"]
    assert first["code"] == "invalid_args"
    assert result.outcome == "no_reply"


def test_invalid_json_is_rejected_before_mcp(tmp_path) -> None:
    trace = tmp_path / "trace.jsonl"
    bad = call("lookup_order", {})
    bad["tool_calls"][0]["arguments"] = "{order_id: 1042"
    run([bad, call("finish", NO_REPLY)], trace)
    result = read_trace(trace)[1]["payload"]["tool_calls"][0]["result"]
    assert result["code"] == "invalid_args"


def test_unknown_tool_is_returned_as_observation(tmp_path) -> None:
    trace = tmp_path / "trace.jsonl"
    result = run([call("send_email", {}), call("finish", NO_REPLY)], trace)

    assert result.status == "finished"
    error = read_trace(trace)[1]["payload"]["tool_calls"][0]["result"]
    assert error["code"] == "unknown_tool"


def test_text_without_tool_call_is_nudged(tmp_path) -> None:
    trace = tmp_path / "trace.jsonl"
    result = run([text("Let me think."), call("finish", NO_REPLY)], trace)

    assert result.status == "finished"
    step = read_trace(trace)[1]["payload"]
    assert step["error"] == "no tool call"
    assert "send_reply" in step["nudge"]


def test_step_limit(tmp_path) -> None:
    trace = tmp_path / "trace.jsonl"
    lookup = call("lookup_order", LOOKUP)
    result = run([lookup, lookup, lookup], trace, max_steps=2)

    assert result.status == "error"
    assert result.error == "step limit reached"
    assert read_trace(trace)[-1]["payload"]["steps"] == 2


def test_run_is_saved_in_sqlite_checkpoint(tmp_path) -> None:
    email = read_email(EMAIL)
    ctx = tool_context(email, "auto")
    config = {"configurable": {"thread_id": "t1"}}

    async def main() -> dict:
        path = str(tmp_path / "checkpoints.sqlite")
        async with AsyncSqliteSaver.from_conn_string(path) as saver:
            graph = build_graph(saver)
            async with Client(build_server(ctx)) as session:
                await run_agent(
                    email,
                    MockClient([call("finish", NO_REPLY)]),
                    session,
                    tmp_path / "trace.jsonl",
                    ctx,
                    graph=graph,
                    thread_id="t1",
                )
        async with AsyncSqliteSaver.from_conn_string(path) as saver:
            state = await build_graph(saver).aget_state(config)
        return state.values

    values = asyncio.run(main())
    assert values["finished"]["outcome"] == "no_reply"
    assert values["step"] == 1

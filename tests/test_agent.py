import asyncio
import json
from pathlib import Path

import pytest
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from mcp import Client

from agent_project import MockClient
from agent_project.agent import (
    RunResult,
    build_tool_context,
    run_agent,
)
from agent_project.graph import build_agent_graph
from agent_project.mail import read_email
from agent_project.mcp.server import build_server

EMAILS = Path(__file__).resolve().parents[1] / "data" / "emails"
EMAIL = EMAILS / "order_status.txt"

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


SEND = {"action": "send"}
REJECT = {"action": "reject"}
REVISE = {"action": "revise", "feedback": "Make it shorter."}


class FakeUser:
    def __init__(self, *decisions: dict) -> None:
        self.decisions = list(decisions)
        self.shown: list[str] = []

    def decide(self, result: RunResult) -> dict:
        self.shown.append(result.reply)
        return self.decisions.pop(0)


class RecordingClient(MockClient):
    def __init__(self, responses: list[dict]) -> None:
        super().__init__(responses)
        self.seen: list[list[dict]] = []

    def complete(self, messages, tools=None) -> dict:
        self.seen.append(list(messages))
        return super().complete(messages, tools)


@pytest.fixture(autouse=True)
def drafts_dir(tmp_path, monkeypatch) -> Path:
    path = tmp_path / "drafts"
    monkeypatch.setattr("agent_project.tools.drafts.DRAFTS_DIR", path)
    return path


@pytest.fixture(autouse=True)
def sent_dir(tmp_path, monkeypatch) -> Path:
    path = tmp_path / "sent"
    monkeypatch.setattr("agent_project.tools.replies.SENT_DIR", path)
    return path


def run(
    responses: list[dict],
    trace: Path,
    user: FakeUser | None = None,
    client: MockClient | None = None,
    email_path: Path = EMAIL,
    **kwargs,
) -> RunResult:
    email = read_email(email_path)
    user = user or FakeUser(REJECT)
    model_client = client or MockClient(responses)
    tool_context = build_tool_context(email=email)
    checkpoints = str(trace.with_suffix(".sqlite"))

    async def main() -> RunResult:
        async with (
            AsyncSqliteSaver.from_conn_string(checkpoints) as checkpointer,
            Client(
                build_server(build_tool_context(email=email))
            ) as mcp_session,
        ):
            graph = build_agent_graph(checkpointer=checkpointer)
            result = await run_agent(
                email=email,
                model_client=model_client,
                mcp_session=mcp_session,
                trace_path=trace,
                tool_context=tool_context,
                graph=graph,
                thread_id="t",
                **kwargs,
            )
            while result.status == "waiting":
                result = await run_agent(
                    email=email,
                    model_client=model_client,
                    mcp_session=mcp_session,
                    trace_path=trace,
                    tool_context=tool_context,
                    graph=graph,
                    thread_id="t",
                    owner_decision=user.decide(result),
                    **kwargs,
                )
            return result

    return asyncio.run(main())


def read_trace(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def tool_names(trace: Path) -> list[str]:
    return [t["function"]["name"] for t in read_trace(trace)[0]["payload"]["tools"]]


def test_confirm_send(tmp_path, sent_dir) -> None:
    trace = tmp_path / "trace.jsonl"
    user = FakeUser(SEND)
    result = run(
        [call("lookup_order", LOOKUP), call("send_reply", REPLY)], trace, user=user
    )

    assert result.status == "finished"
    assert result.choice == "send"
    text = (sent_dir / result.sent).read_text(encoding="utf-8")
    assert "To: anna.weber@example.com" in text
    assert "Subject: Re: " in text
    assert REPLY["text"] in text
    records = read_trace(trace)
    events = [r["event"] for r in records]
    assert events == ["run_start", "step", "step", "review", "run_end"]
    assert records[3]["payload"]["action"] == "send"
    assert records[1]["payload"]["tool_calls"][0]["via"] == "mcp"
    assert records[2]["payload"]["tool_calls"][0]["via"] == "local"


def test_confirm_reject_writes_nothing(tmp_path, drafts_dir, sent_dir) -> None:
    trace = tmp_path / "trace.jsonl"
    result = run([call("send_reply", REPLY)], trace, user=FakeUser(REJECT))

    assert result.status == "finished"
    assert result.choice == "reject"
    assert not sent_dir.exists()
    assert not drafts_dir.exists()


def test_only_one_reply_per_run(tmp_path, sent_dir) -> None:
    trace = tmp_path / "trace.jsonl"
    user = FakeUser(SEND)
    twice = call("send_reply", REPLY)
    twice["tool_calls"].append({**twice["tool_calls"][0], "id": "call_2"})
    run([twice], trace, user=user)

    assert len(user.shown) == 1
    assert len(list(sent_dir.iterdir())) == 1


def test_revise_sends_feedback_to_model_and_asks_again(tmp_path, sent_dir) -> None:
    trace = tmp_path / "trace.jsonl"
    user = FakeUser(REVISE, SEND)
    second = {"outcome": "reply", "text": "Shipped."}
    client = RecordingClient([call("send_reply", REPLY), call("send_reply", second)])
    result = run([], trace, user=user, client=client)

    assert user.shown == [REPLY["text"], "Shipped."]
    assert result.reply == "Shipped."
    feedback = json.loads(client.seen[1][-1]["content"])
    assert feedback["owner_feedback"] == "Make it shorter."
    reviews = [r["payload"] for r in read_trace(trace) if r["event"] == "review"]
    assert [r["action"] for r in reviews] == ["revise", "send"]


def test_revise_at_step_limit_ends_with_error(tmp_path) -> None:
    trace = tmp_path / "trace.jsonl"
    result = run([call("send_reply", REPLY)], trace, user=FakeUser(REVISE), max_steps=1)

    assert result.status == "error"
    assert result.error == "step limit reached"


def test_pause_does_not_repeat_tool_calls(tmp_path) -> None:
    trace = tmp_path / "trace.jsonl"
    both = call("lookup_order", LOOKUP)
    both["tool_calls"] += call("send_reply", REPLY)["tool_calls"]
    run([both], trace, user=FakeUser(SEND))

    steps = [r for r in read_trace(trace) if r["event"] == "step"]
    assert len(steps) == 1


def test_resume_after_restart(tmp_path, sent_dir) -> None:
    trace = tmp_path / "trace.jsonl"
    checkpoints = str(tmp_path / "checkpoints.sqlite")
    email = read_email(EMAIL)
    tool_context = build_tool_context(email=email)

    async def start() -> RunResult:
        async with (
            AsyncSqliteSaver.from_conn_string(checkpoints) as checkpointer,
            Client(build_server(tool_context)) as mcp_session,
        ):
            return await run_agent(
                email=email,
                model_client=MockClient([call("send_reply", REPLY)]),
                mcp_session=mcp_session,
                trace_path=trace,
                tool_context=tool_context,
                graph=build_agent_graph(checkpointer=checkpointer),
                thread_id="t",
            )

    async def resume() -> RunResult:
        async with (
            AsyncSqliteSaver.from_conn_string(checkpoints) as checkpointer,
            Client(build_server(tool_context)) as mcp_session,
        ):
            return await run_agent(
                email=email,
                model_client=MockClient([]),
                mcp_session=mcp_session,
                trace_path=trace,
                tool_context=tool_context,
                graph=build_agent_graph(checkpointer=checkpointer),
                thread_id="t",
                owner_decision=SEND,
            )

    assert asyncio.run(start()).status == "waiting"
    result = asyncio.run(resume())
    assert result.choice == "send"
    assert (sent_dir / result.sent).is_file()


def test_tool_schemas(tmp_path) -> None:
    trace = tmp_path / "trace.jsonl"
    run([call("finish", NO_REPLY)], trace)
    assert tool_names(trace) == [
        "lookup_order",
        "load_skill",
        "save_draft",
        "search_knowledge",
        "inspect_photo",
        "send_reply",
        "finish",
    ]

    order_id = read_trace(trace)[0]["payload"]["tools"][0]["function"]["parameters"]
    assert order_id["properties"]["order_id"]["pattern"] == r"^\d{4}$"


def test_save_draft_saves_and_ends_without_review(tmp_path, drafts_dir) -> None:
    trace = tmp_path / "trace.jsonl"
    user = FakeUser(SEND)
    responses = [call("lookup_order", LOOKUP), call("save_draft", REPLY)]
    result = run(responses, trace, user=user)

    assert result.status == "finished"
    assert result.outcome == "reply"
    assert result.reply == REPLY["text"]
    assert (drafts_dir / result.draft).is_file()
    assert read_trace(trace)[2]["payload"]["tool_calls"][0]["via"] == "mcp"
    assert not user.shown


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
    tool_context = build_tool_context(email=email)
    config = {"configurable": {"thread_id": "t1"}}

    async def main() -> dict:
        path = str(tmp_path / "checkpoints.sqlite")
        async with AsyncSqliteSaver.from_conn_string(path) as checkpointer:
            graph = build_agent_graph(checkpointer=checkpointer)
            async with Client(build_server(tool_context)) as mcp_session:
                await run_agent(
                    email=email,
                    model_client=MockClient([call("finish", NO_REPLY)]),
                    mcp_session=mcp_session,
                    trace_path=tmp_path / "trace.jsonl",
                    tool_context=tool_context,
                    graph=graph,
                    thread_id="t1",
                )
        async with AsyncSqliteSaver.from_conn_string(path) as checkpointer:
            state = await build_agent_graph(checkpointer=checkpointer).aget_state(
                config
            )
        return state.values

    values = asyncio.run(main())
    assert values["finished"]["outcome"] == "no_reply"
    assert values["step"] == 1


def test_search_again_then_answer_follows_the_evidence(tmp_path, monkeypatch) -> None:
    trace = tmp_path / "trace.jsonl"
    searched = []

    def fake_search(query: str) -> list[dict]:
        searched.append(query)
        source = "returns.md#exchanges" if "exchange" in query else "about.md#privacy"
        return [{"source": source, "text": "Fragment.", "score": 0.7}]

    monkeypatch.setattr(
        "agent_project.graph.retrieval_nodes.search_knowledge", fake_search
    )
    search = {"question": "Can I swap my mug?"}
    client = RecordingClient(
        [
            call("search_knowledge", search),
            text('{"verdict": "retry", "better_query": "exchange an item"}'),
            text('{"verdict": "complete"}'),
            call("finish", NO_REPLY),
        ]
    )
    result = run([], trace, client=client)

    assert result.status == "finished"
    assert searched == ["Can I swap my mug?", "exchange an item"]
    retrievals = [r["payload"] for r in read_trace(trace) if r["event"] == "retrieval"]
    assert [r["verdict"] for r in retrievals] == ["retry", "complete"]
    tool_result = json.loads(client.seen[-1][-1]["content"])
    assert tool_result["verdict"] == "complete"
    assert tool_result["queries"] == ["Can I swap my mug?", "exchange an item"]
    assert tool_result["results"][0]["source"] == "returns.md#exchanges"


def test_escalation_drafts_a_reply_from_the_owner_decision(tmp_path, sent_dir) -> None:
    trace = tmp_path / "trace.jsonl"
    escalate = {"outcome": "escalate", "note": "No rule for gift wrapping."}
    reply = {"outcome": "reply", "text": "Hello Anna, we wrap gifts for free."}
    decision = {"action": "revise", "feedback": "We wrap gifts for free."}
    user = FakeUser(decision, SEND)
    result = run(
        [call("finish", escalate), call("send_reply", reply)], trace, user=user
    )

    assert user.shown == ["", reply["text"]]
    assert result.outcome == "reply"
    assert result.choice == "send"
    assert reply["text"] in (sent_dir / result.sent).read_text(encoding="utf-8")


def test_no_escalation_after_owner_feedback(tmp_path, sent_dir) -> None:
    trace = tmp_path / "trace.jsonl"
    escalate = {"outcome": "escalate", "note": "The owner contradicts the order."}
    responses = [
        call("send_reply", REPLY),
        call("finish", escalate),
        call("send_reply", {"outcome": "reply", "text": "We will send it anyway."}),
    ]
    user = FakeUser(REVISE, SEND)
    result = run(responses, trace, user=user)

    blocked = [
        c["result"]
        for r in read_trace(trace)
        if r["event"] == "step"
        for c in r["payload"]["tool_calls"]
        if c["name"] == "finish"
    ]
    assert blocked[0]["code"] == "not_allowed"
    assert result.choice == "send"
    assert result.reply == "We will send it anyway."


def test_inspect_photo_sends_the_photo_in_a_separate_call(tmp_path) -> None:
    trace = tmp_path / "trace.jsonl"
    client = RecordingClient(
        [
            call("inspect_photo", {}),
            text("A crack runs through the glaze."),
            call("finish", NO_REPLY),
        ]
    )
    result = run([], trace, client=client, email_path=EMAILS / "mug_crack.txt")

    assert "Attachment: mug_crack.webp" in client.seen[0][1]["content"]
    _, image = client.seen[1][1]["content"]
    assert image["image_url"]["url"].startswith("data:image/")
    tool_result = read_trace(trace)[1]["payload"]["tool_calls"][0]["result"]
    assert tool_result == {"ok": True, "description": "A crack runs through the glaze."}
    assert result.steps == 3


def test_inspect_photo_without_attachment_is_not_found(tmp_path) -> None:
    trace = tmp_path / "trace.jsonl"
    run([call("inspect_photo", {}), call("finish", NO_REPLY)], trace)
    tool_result = read_trace(trace)[1]["payload"]["tool_calls"][0]["result"]
    assert tool_result["code"] == "not_found"


def test_invalid_evidence_verdict_is_asked_again(tmp_path, monkeypatch) -> None:
    trace = tmp_path / "trace.jsonl"
    monkeypatch.setattr(
        "agent_project.graph.retrieval_nodes.search_knowledge",
        lambda query: [{"source": "a.md#b", "text": "Fragment.", "score": 0.7}],
    )
    responses = [
        call("search_knowledge", {"question": "Q?"}),
        text("I think the fragments answer it."),
        text('{"verdict": "complete"}'),
        call("finish", NO_REPLY),
    ]
    run(responses, trace)
    retrieval = next(r for r in read_trace(trace) if r["event"] == "retrieval")
    assert retrieval["payload"]["verdict"] == "complete"


def test_escalation_may_cite_only_retrieved_sources(tmp_path) -> None:
    trace = tmp_path / "trace.jsonl"
    escalate = {
        "outcome": "escalate",
        "note": "Crack in the glaze.",
        "citations": ["damage_claims.md#small-chips-and-flaws"],
    }
    result = run(
        [call("finish", escalate), call("finish", NO_REPLY)], trace
    )

    first = read_trace(trace)[1]["payload"]["tool_calls"][0]["result"]
    assert first["code"] == "invalid_citation"
    assert result.outcome == "no_reply"


def test_no_reply_is_refused_after_the_sender_order_was_found(tmp_path) -> None:
    trace = tmp_path / "trace.jsonl"
    responses = [
        call("lookup_order", LOOKUP),
        call("finish", NO_REPLY),
        call("save_draft", {"outcome": "needs_info", "text": "Please send a photo."}),
    ]
    result = run(responses, trace)

    refused = read_trace(trace)[2]["payload"]["tool_calls"][0]["result"]
    assert refused["code"] == "not_allowed"
    assert result.outcome == "needs_info"


def test_no_reply_is_refused_when_the_order_was_found_in_the_same_step(
    tmp_path,
) -> None:
    trace = tmp_path / "trace.jsonl"
    both = call("lookup_order", LOOKUP)
    both["tool_calls"] += call("finish", NO_REPLY)["tool_calls"]
    responses = [
        both,
        call("save_draft", {"outcome": "needs_info", "text": "Please send a photo."}),
    ]
    result = run(responses, trace)

    refused = read_trace(trace)[1]["payload"]["tool_calls"][1]["result"]
    assert refused["code"] == "not_allowed"
    assert result.outcome == "needs_info"


def test_no_reply_is_refused_when_the_order_belongs_to_someone_else(tmp_path) -> None:
    trace = tmp_path / "trace.jsonl"
    responses = [
        call("lookup_order", {"order_id": "1045"}),
        call("finish", NO_REPLY),
        call("send_reply", {"outcome": "reply", "text": "I cannot share details of this order."}),
    ]
    result = run(responses, trace)

    assert read_trace(trace)[2]["payload"]["tool_calls"][0]["result"]["code"] == "not_allowed"
    assert result.outcome == "reply"


def test_reply_without_citation_is_refused_after_a_complete_search(tmp_path, monkeypatch) -> None:
    trace = tmp_path / "trace.jsonl"
    monkeypatch.setattr(
        "agent_project.graph.retrieval_nodes.search_knowledge",
        lambda query: [{"source": "care_and_safety.md#dishwasher", "text": "Fragment.", "score": 0.8}],
    )
    responses = [
        call("search_knowledge", {"question": "Can I put the mug in the dishwasher?"}),
        text('{"verdict": "complete"}'),
        call("send_reply", {"outcome": "reply", "text": "Yes."}),
        call(
            "send_reply",
            {"outcome": "reply", "text": "Yes.", "citations": ["care_and_safety.md#dishwasher"]},
        ),
    ]
    result = run(responses, trace)

    refused = [r for r in read_trace(trace) if r["event"] == "step"][1]["payload"]["tool_calls"][0]["result"]
    assert refused["code"] == "missing_citation"
    assert result.citations == ["care_and_safety.md#dishwasher"]

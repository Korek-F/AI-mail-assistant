import asyncio
import queue
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

import streamlit as st
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from agent_project.agent import run_agent, tool_context
from agent_project.graph import build_graph
from agent_project.llm import OpenRouterClient
from agent_project.mail import read_email
from agent_project.mcp_client import stdio_server
from agent_project.paths import CHECKPOINTS_PATH, EMAILS_DIR, TRACES_DIR
from agent_project.trace_report import write_markdown_trace

ICONS = {
    "queued": "⏳",
    "running": "⚙️",
    "reply": "✉️",
    "needs_info": "❓",
    "no_reply": "🚫",
    "stopped": "⚠️",
}


def thread_config(thread_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": thread_id}}


async def process(graph, thread_id: str, path: Path) -> None:
    email = read_email(path)
    ctx = tool_context(email, "auto")
    trace_path = TRACES_DIR / f"{thread_id}.jsonl"
    async with stdio_server(ctx) as session:
        await run_agent(
            email,
            OpenRouterClient(),
            session,
            trace_path,
            ctx,
            graph=graph,
            thread_id=thread_id,
        )
    write_markdown_trace(trace_path)


class Worker:
    def __init__(self) -> None:
        self.jobs: queue.Queue[tuple[str, Path]] = queue.Queue()
        self.status: dict[str, str] = {}
        threading.Thread(target=asyncio.run, args=(self.serve(),), daemon=True).start()

    def submit(self, path: Path) -> str:
        thread_id = f"{datetime.now():%Y%m%d-%H%M%S-%f}_{path.stem}"
        self.status[thread_id] = "queued"
        self.jobs.put((thread_id, path))
        return thread_id

    async def serve(self) -> None:
        async with AsyncSqliteSaver.from_conn_string(str(CHECKPOINTS_PATH)) as saver:
            graph = build_graph(saver)
            while True:
                thread_id, path = await asyncio.to_thread(self.jobs.get)
                self.status[thread_id] = "running"
                try:
                    await process(graph, thread_id, path)
                    del self.status[thread_id]
                except Exception as exc:
                    self.status[thread_id] = f"error: {exc}"


@st.cache_resource
def worker() -> Worker:
    CHECKPOINTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    return Worker()


@st.cache_resource
def reader():
    CHECKPOINTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    saver = SqliteSaver(sqlite3.connect(CHECKPOINTS_PATH, check_same_thread=False))
    saver.setup()
    return build_graph(saver)


def thread_ids(graph) -> list[str]:
    saved = {
        c.config["configurable"]["thread_id"] for c in graph.checkpointer.list(None)
    }
    return sorted(saved | worker().status.keys(), reverse=True)


def thread_status(graph, thread_id: str) -> str:
    if thread_id in worker().status:
        return worker().status[thread_id]
    finished = graph.get_state(thread_config(thread_id)).values.get("finished")
    return finished["outcome"] if finished else "stopped"


def label(thread_id: str, status: str) -> str:
    stamp, name = thread_id.split("_", 1)
    time = stamp[9:15]
    icon = ICONS.get(status, "❌")
    return f"{icon} {name} · {time[:2]}:{time[2:4]}:{time[4:]}"


def show_log(messages: list[dict[str, Any]]) -> None:
    results = {m["tool_call_id"]: m["content"] for m in messages if m["role"] == "tool"}
    for message in messages[2:]:
        if message["role"] != "assistant":
            continue
        if message.get("content"):
            st.markdown(message["content"])
        for call in message.get("tool_calls", []):
            function = call["function"]
            st.code(
                f"{function['name']}({function['arguments']})\n"
                f"→ {results.get(call['id'], '...')}",
                language=None,
                wrap_lines=True,
            )


def show_email(messages: list[dict[str, Any]]) -> None:
    content = messages[1]["content"]
    st.text(content.split("<email>\n", 1)[1].rsplit("\n</email>", 1)[0])


def show_result(finished: dict[str, Any] | None, status: str) -> None:
    if not finished:
        st.info(status)
        return
    st.markdown(f"**Outcome:** `{finished['outcome']}`")
    if finished.get("reply"):
        st.text(finished["reply"])
    if finished.get("note"):
        st.caption(finished["note"])
    if finished.get("draft"):
        st.caption(f"Draft: output/drafts/{finished['draft']}")


@st.fragment(run_every=2)
def inbox(graph) -> None:
    ids = thread_ids(graph)
    statuses = {thread_id: thread_status(graph, thread_id) for thread_id in ids}
    with st.sidebar:
        st.header("Threads")
        for thread_id in ids:
            if st.button(label(thread_id, statuses[thread_id]), key=thread_id):
                st.session_state.selected = thread_id

    selected = st.session_state.get("selected")
    if not selected:
        st.info("Send an email in from the sidebar.")
        return

    status = statuses.get(selected, "queued")
    values = graph.get_state(thread_config(selected)).values
    messages = values.get("messages", [])
    log_column, side_column = st.columns([3, 2])
    with log_column:
        st.subheader("Agent")
        st.caption(f"{label(selected, status)} · {status}")
        show_log(messages)
    with side_column:
        st.subheader("Customer email")
        if messages:
            show_email(messages)
        st.subheader("Proposed reply")
        show_result(values.get("finished"), status)


def main() -> None:
    st.set_page_config(page_title="Mail assistant", layout="wide")
    with st.sidebar:
        st.header("Send an email in")
        for path in sorted(EMAILS_DIR.glob("*.txt")):
            if st.button(path.stem, key=f"send_{path.stem}"):
                st.session_state.selected = worker().submit(path)
    inbox(reader())


main()

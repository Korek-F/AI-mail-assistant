import asyncio
import itertools
import queue
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

import streamlit as st
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from agent_project.agent import (
    build_tool_context,
    resume_agent_run,
    start_agent_run,
)
from agent_project.graph import build_agent_graph
from agent_project.history import build_history, fragment_texts, read_trace
from agent_project.llm import OpenRouterClient
from agent_project.mail import read_email
from agent_project.mcp_client import stdio_server
from agent_project.paths import CHECKPOINTS_PATH, EMAILS_DIR, TRACES_DIR
from agent_project.trace_report import write_markdown_trace


def build_thread_config(thread_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": thread_id}}


def email_path_for_thread(thread_id: str) -> Path:
    return EMAILS_DIR / f"{thread_id.split('_', 1)[1]}.txt"


async def run_thread_job(
    graph, thread_id: str, owner_decision: dict[str, str] | None
) -> None:
    email = read_email(email_path_for_thread(thread_id=thread_id))
    tool_context = build_tool_context(email=email, mode="confirm")
    trace_path = TRACES_DIR / f"{thread_id}.jsonl"
    async with stdio_server(ctx=tool_context) as mcp_session:
        if owner_decision is None:
            await start_agent_run(
                email=email,
                model_client=OpenRouterClient(),
                mcp_session=mcp_session,
                trace_path=trace_path,
                tool_context=tool_context,
                graph=graph,
                thread_id=thread_id,
            )
        else:
            await resume_agent_run(
                owner_decision=owner_decision,
                model_client=OpenRouterClient(),
                mcp_session=mcp_session,
                trace_path=trace_path,
                tool_context=tool_context,
                graph=graph,
                thread_id=thread_id,
            )
    write_markdown_trace(trace_path=trace_path)


class BackgroundWorker:
    def __init__(self) -> None:
        self.jobs: queue.PriorityQueue = queue.PriorityQueue()
        self.job_order = itertools.count()
        self.status: dict[str, str] = {}
        threading.Thread(
            target=asyncio.run, args=(self.process_queue(),), daemon=True
        ).start()

    def enqueue_email(self, email_path: Path) -> str:
        thread_id = f"{datetime.now():%Y%m%d-%H%M%S-%f}_{email_path.stem}"
        self.status[thread_id] = "queued"
        self.jobs.put((1, next(self.job_order), thread_id, None))
        return thread_id

    def enqueue_decision(self, thread_id: str, owner_decision: dict[str, str]) -> None:
        self.status[thread_id] = "queued"
        self.jobs.put((0, next(self.job_order), thread_id, owner_decision))

    async def process_queue(self) -> None:
        async with AsyncSqliteSaver.from_conn_string(
            str(CHECKPOINTS_PATH)
        ) as checkpointer:
            graph = build_agent_graph(checkpointer=checkpointer)
            while True:
                _, _, thread_id, owner_decision = await asyncio.to_thread(self.jobs.get)
                self.status[thread_id] = "running"
                try:
                    await run_thread_job(
                        graph=graph,
                        thread_id=thread_id,
                        owner_decision=owner_decision,
                    )
                    del self.status[thread_id]
                except Exception as exc:
                    self.status[thread_id] = f"error: {exc}"


@st.cache_resource
def get_worker() -> BackgroundWorker:
    CHECKPOINTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    return BackgroundWorker()


@st.cache_resource
def get_read_only_graph():
    CHECKPOINTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(CHECKPOINTS_PATH, check_same_thread=False)
    checkpointer = SqliteSaver(conn=connection)
    checkpointer.setup()
    return build_agent_graph(checkpointer=checkpointer)


def list_thread_ids(graph) -> list[str]:
    saved = {
        checkpoint.config["configurable"]["thread_id"]
        for checkpoint in graph.checkpointer.list(None)
    }
    return sorted(saved | get_worker().status.keys(), reverse=True)


def get_thread_status(graph, thread_id: str) -> str:
    if thread_id in get_worker().status:
        return get_worker().status[thread_id]
    snapshot = graph.get_state(build_thread_config(thread_id=thread_id))
    finished = snapshot.values.get("finished")
    if finished:
        return finished["outcome"]
    return "waiting" if "review" in snapshot.next else "stopped"


def format_thread_label(thread_id: str, status: str) -> str:
    stamp, email_name = thread_id.split("_", 1)
    time = stamp[9:15]
    return f"[{status}] {email_name} · {time[:2]}:{time[2:4]}:{time[4:]}"


def render_agent_log(thread_id: str) -> None:
    trace_path = TRACES_DIR / f"{thread_id}.jsonl"
    for entry in build_history(records=read_trace(trace_path=trace_path)):
        if entry.title and not entry.details:
            st.caption(entry.title)
        if entry.note:
            st.caption(entry.note)
        if entry.text:
            st.text(entry.text)
        for tool_call in entry.tool_calls:
            summary = ", ".join(str(value) for value in tool_call.arguments.values())
            if len(summary) > 80:
                summary = summary[:77] + "..."
            with st.expander(f"`{tool_call.name}` [{tool_call.status}] {summary}"):
                st.caption("Arguments")
                st.json(tool_call.arguments)
                if tool_call.new_result:
                    st.caption(f"Result: {tool_call.status}")
                    st.json(tool_call.new_result, expanded=1)
        if entry.details:
            with st.expander(entry.title or "Details"):
                st.json(entry.details, expanded=1)


def render_customer_email(messages: list[dict[str, Any]]) -> None:
    content = messages[1]["content"]
    st.text(content.split("<email>\n", 1)[1].rsplit("\n</email>", 1)[0])


def render_reply_panel(
    thread_id: str, state_values: dict[str, Any], status: str
) -> None:
    finished = state_values.get("finished")
    proposal = state_values.get("proposal")
    worker = get_worker()
    if status == "waiting" and proposal:
        escalated = proposal["outcome"] == "escalate"
        st.markdown(f"**Outcome:** `{proposal['outcome']}`")
        if proposal.get("note"):
            st.caption(proposal["note"])
        reply_text = st.text_area(
            "Your reply" if escalated else "Reply (you can edit it)",
            value=proposal["reply"],
            key=f"reply_{thread_id}",
            height=220,
        )
        send_column, reject_column = st.columns(2)
        if send_column.button("Send", key=f"send_{thread_id}", type="primary"):
            if reply_text.strip():
                worker.enqueue_decision(
                    thread_id=thread_id,
                    owner_decision={"action": "send", "text": reply_text},
                )
            else:
                st.warning("Write the reply first.")
        reject_label = "Close without reply" if escalated else "Reject"
        if reject_column.button(reject_label, key=f"reject_{thread_id}"):
            worker.enqueue_decision(
                thread_id=thread_id, owner_decision={"action": "reject"}
            )
        if escalated:
            return
        feedback = st.text_area("What should change?", key=f"feedback_{thread_id}")
        if st.button("Revise", key=f"revise_{thread_id}"):
            if feedback.strip():
                worker.enqueue_decision(
                    thread_id=thread_id,
                    owner_decision={"action": "revise", "feedback": feedback},
                )
            else:
                st.warning("Write what should change first.")
        return
    if not finished:
        st.info(status)
        return
    st.markdown(f"**Outcome:** `{finished['outcome']}`")
    if finished.get("choice"):
        st.markdown(f"**Decision:** {finished['choice']}")
    if finished.get("reply"):
        st.text(finished["reply"])
    if finished.get("note"):
        st.caption(finished["note"])
    if finished.get("sent"):
        st.caption(f"Sent: sent/{finished['sent']}")


@st.fragment(run_every=2)
def render_inbox(graph) -> None:
    thread_ids = list_thread_ids(graph=graph)
    statuses = {
        thread_id: get_thread_status(graph=graph, thread_id=thread_id)
        for thread_id in thread_ids
    }
    with st.sidebar:
        st.header("Threads")
        for thread_id in thread_ids:
            label = format_thread_label(thread_id=thread_id, status=statuses[thread_id])
            if st.button(label, key=thread_id):
                st.session_state.selected = thread_id

    selected = st.session_state.get("selected")
    if not selected:
        st.info("Send an email in from the sidebar.")
        return

    status = statuses.get(selected, "queued")
    state_values = graph.get_state(build_thread_config(thread_id=selected)).values
    messages = state_values.get("messages", [])
    log_column, side_column = st.columns([3, 2])
    with log_column:
        st.subheader("Agent")
        st.caption(format_thread_label(thread_id=selected, status=status))
        render_agent_log(thread_id=selected)
    with side_column:
        st.subheader("Customer email")
        if messages:
            render_customer_email(messages=messages)
        st.subheader("Proposed reply")
        render_reply_panel(thread_id=selected, state_values=state_values, status=status)
        if state_values.get("citations"):
            st.subheader("Sources used")
            texts = fragment_texts(messages=messages)
            for source in state_values["citations"]:
                st.markdown(f"`{source}`")
                st.text(texts.get(source, "Text not found in this thread."))


def main() -> None:
    st.set_page_config(page_title="Mail assistant", layout="wide")
    with st.sidebar:
        st.header("Send an email in")
        for email_path in sorted(EMAILS_DIR.glob("*.txt")):
            if st.button(email_path.stem, key=f"in_{email_path.stem}"):
                st.session_state.selected = get_worker().enqueue_email(
                    email_path=email_path
                )
    render_inbox(graph=get_read_only_graph())


main()

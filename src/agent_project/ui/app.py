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

from agent_project.agent import build_tool_context, run_agent
from agent_project.graph import build_agent_graph
from agent_project.graph.state import Proposal
from agent_project.history.entries import build_history, fragment_texts, read_trace
from agent_project.history.trace_report import write_markdown_trace
from agent_project.llm import OpenRouterClient
from agent_project.mail import read_email
from agent_project.mcp.client import stdio_server
from agent_project.paths import CHECKPOINTS_PATH, EMAILS_DIR, TRACES_DIR


def build_thread_config(thread_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": thread_id}}


def email_path_for_thread(thread_id: str) -> Path:
    return EMAILS_DIR / f"{thread_id.split('_', 1)[1]}.txt"


async def run_thread_job(
    graph, thread_id: str, owner_decision: dict[str, str] | None
) -> None:
    email = read_email(email_path_for_thread(thread_id=thread_id))
    tool_context = build_tool_context(email=email)
    trace_path = TRACES_DIR / f"{thread_id}.jsonl"
    async with stdio_server(ctx=tool_context) as mcp_session:
        await run_agent(
            email=email,
            model_client=OpenRouterClient(),
            mcp_session=mcp_session,
            trace_path=trace_path,
            tool_context=tool_context,
            graph=graph,
            thread_id=thread_id,
            owner_decision=owner_decision,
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
    if "review" not in snapshot.next:
        return "stopped"
    proposal = snapshot.values.get("proposal")
    return "escalated" if proposal and proposal.outcome == "escalate" else "waiting"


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


def render_escalation(thread_id: str, proposal: Proposal) -> None:
    key = f"{thread_id}_{proposal.tool_call_id}"
    st.subheader("Your decision is needed")
    st.caption(proposal.note)
    decision = st.text_area(
        "Your decision (the agent drafts the reply from it)",
        key=f"decision_{key}",
        height=150,
    )
    draft_column, close_column = st.columns(2)
    if draft_column.button("Draft reply", key=f"draft_{key}", type="primary"):
        if decision.strip():
            get_worker().enqueue_decision(
                thread_id=thread_id,
                owner_decision={"action": "revise", "feedback": decision},
            )
        else:
            st.warning("Write your decision first.")
    if close_column.button("Close without reply", key=f"close_{key}"):
        get_worker().enqueue_decision(
            thread_id=thread_id, owner_decision={"action": "reject"}
        )


def render_proposal(thread_id: str, proposal: Proposal) -> None:
    key = f"{thread_id}_{proposal.tool_call_id}"
    st.subheader("Proposed reply")
    st.caption(f"Outcome: {proposal.outcome}")
    reply = st.text_area(
        "Reply (you can edit it)",
        value=proposal.reply,
        key=f"reply_{key}",
        height=220,
    )
    send_column, close_column = st.columns(2)
    if send_column.button("Send", key=f"send_{key}", type="primary"):
        if reply.strip():
            get_worker().enqueue_decision(
                thread_id=thread_id, owner_decision={"action": "send", "text": reply}
            )
        else:
            st.warning("Write the reply first.")
    if close_column.button("Close without reply", key=f"close_{key}"):
        get_worker().enqueue_decision(
            thread_id=thread_id, owner_decision={"action": "reject"}
        )
    feedback = st.text_area("Or tell the agent what to change", key=f"feedback_{key}")
    if st.button("Revise", key=f"revise_{key}"):
        if feedback.strip():
            get_worker().enqueue_decision(
                thread_id=thread_id,
                owner_decision={"action": "revise", "feedback": feedback},
            )
        else:
            st.warning("Write what should change first.")


def render_result(finished: dict[str, Any]) -> None:
    st.subheader("Result")
    st.caption(f"Outcome: {finished['outcome']}")
    if finished.get("choice"):
        st.markdown(f"**Your decision:** {finished['choice']}")
    if finished.get("reply"):
        st.text(finished["reply"])
    if finished.get("note"):
        st.caption(finished["note"])
    if finished.get("sent"):
        st.caption(f"Sent: output/sent/{finished['sent']}")


def render_reply_panel(
    thread_id: str, state_values: dict[str, Any], status: str
) -> None:
    proposal = state_values.get("proposal")
    if status == "escalated" and proposal:
        render_escalation(thread_id=thread_id, proposal=proposal)
    elif status == "waiting" and proposal:
        render_proposal(thread_id=thread_id, proposal=proposal)
    elif state_values.get("finished"):
        render_result(finished=state_values["finished"])
    else:
        st.subheader("Status")
        st.info(status)


@st.fragment(run_every=2)
def render_inbox(graph) -> None:
    thread_ids = list_thread_ids(graph=graph)
    statuses = {
        thread_id: get_thread_status(graph=graph, thread_id=thread_id)
        for thread_id in thread_ids
    }
    with st.sidebar:
        st.header("Threads")
        thread_list = st.container(gap=None)
        for thread_id in thread_ids:
            label = format_thread_label(thread_id=thread_id, status=statuses[thread_id])
            if thread_list.button(label, key=thread_id, type="tertiary"):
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
        attachment = read_email(email_path_for_thread(thread_id=selected)).attachment
        if attachment:
            st.image(str(attachment))
        render_reply_panel(thread_id=selected, state_values=state_values, status=status)
        proposal, finished = state_values.get("proposal"), state_values.get("finished")
        citations = proposal.citations if proposal else (finished or {}).get("citations")
        if citations:
            st.subheader("Sources used")
            texts = fragment_texts(messages=messages)
            for source in citations:
                st.markdown(f"`{source}`")
                st.text(texts.get(source, "Text not found in this thread."))


def main() -> None:
    st.set_page_config(page_title="Mail assistant", layout="wide")
    with st.sidebar:
        st.header("Send an email in")
        email_names = [path.stem for path in sorted(EMAILS_DIR.glob("*.txt"))]
        email_name = st.selectbox("Email", email_names, label_visibility="collapsed")
        if st.button("Send in", type="primary"):
            st.session_state.selected = get_worker().enqueue_email(
                email_path=EMAILS_DIR / f"{email_name}.txt"
            )
    render_inbox(graph=get_read_only_graph())


main()

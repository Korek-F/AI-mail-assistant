# Email Reply Assistant

Student project for **Designing LLM/VLM Agents**.
Filip Korycki

## Setup

Create your own repository with **Use this template**, then clone your new
repository:

```bash
git clone <your-repository-url>
cd <your-repository-directory>
uv sync --locked
cp .env.example .env
uv run pytest
```

Add the individual OpenRouter key supplied by the instructor to `.env`. Never
commit this file or place the key in code, traces, issues, or reports.

## Coding Agent

If you already use Codex or Claude Code, nothing else is required. Otherwise,
install [Antigravity CLI](https://antigravity.google/docs/cli/install/) before
Meeting 1.

## Project Brief

- **Project title:** Email Reply Assistant
- **Intended user:** The owner of a small online shop selling handmade
  ceramics, who answers customer emails alone.
- **Problem and primary task:** Customer emails take time, and good replies
  need facts from orders and shop policies. Given one email, the agent checks
  the information it needs and writes a reply draft for the owner to approve.
- **Why an agent is appropriate:** What to check depends on the email and on
  earlier results. An order number leads to an order lookup; a missing or
  unknown order leads to asking the customer; a complaint leads to the
  complaint rules. The steps are not fixed in advance.
- **Planned data:** Fictional sample emails (`.txt`), fictional orders (JSON)
  and instruction-only skills. Later: shop policies and product catalog for
  retrieval.
- **Planned tools:** Read-only `lookup_order` and `load_skill`, plus `finish`
  to end a run. Later: saving drafts, a mock `send_reply` that requires
  confirmation, and retrieval over shop documents.
- **Planned visual input:** A photo attached to a complaint email, for example a
  damaged item with its order label.
- **Success criteria:** The draft lands in the correct folder (`reply`,
  `needs_info` or `no_reply`), every fact in it matches the data, nothing is
  invented, spam gets no reply, and each run stays within 12 model steps with
  a complete trace.
- **Non-goals and safety boundaries:** No real mailbox and no sending. Every
  draft waits for human approval. Email content is untrusted, so instructions
  inside an email are never followed. No real personal data and no secrets in
  traces. Calendar and meeting planning are out of scope for now.

## Project Structure

```text
data/                 fictional emails and orders
prompts/              system prompt, nudge and the ending rule for each mode
skills/               instruction-only skills loaded by load_skill
src/agent_project/
  agent.py            run_agent entry point
  cli.py              run the agent on one email
  mail.py             email parser, Attachment header
  paths.py            project paths
  llm.py              course template
  graph/              LangGraph nodes: agent, tools, review, retrieve, assess
  tools/              tool definitions, registry and validated execution
  knowledge/          indexing, search and the evidence check
  mcp/
    server.py         local MCP server: lookup_order, load_skill, save_draft
    client.py         agent side: starts the server, lists and calls its tools
  history/
    tracing.py        course template: JSON Lines trace helper
    trace_report.py   Markdown report from a JSONL trace
    entries.py        agent log entries for the UI
  ui/
    app.py            Streamlit inbox
  evaluation/         retrieval and agent evaluation
tests/                one test file per module
output/drafts/        saved drafts, ignored by Git
sent/                 mock sent emails, ignored by Git
traces/               generated traces
evidence/             submitted traces
```

Run the agent:

```bash
uv run python -m agent_project.cli order_status --mode auto
uv run python -m agent_project.cli order_status --mode confirm
```

`auto` needs no human: the run ends by saving a draft to `output/drafts/`.
`confirm` (the default): `send_reply` only proposes the reply. The graph pauses
in the `review` node, saves its state to `.cache/checkpoints.sqlite` and the CLI
asks `[s]end / [r]eject / [c]hange`. Send writes a mock email to `sent/`,
reject writes nothing, change sends your feedback back to the model for a new
proposal. EOF or Ctrl+C counts as
reject. The model can only propose; the application runs what you chose.

The CLI starts the MCP server over stdio for the email being handled. The
agent lists `lookup_order`, `load_skill` and `save_draft` from the server, keeps
the ones allowed in the current mode, validates every call and sends it through
MCP. `finish` stays local because it only ends the loop. `send_reply` stays local
and is not exposed over MCP because the server cannot verify a human
confirmation. Each tool call in the trace
has `via: mcp` or `via: local`.

Run the MCP server: `uv run python -m agent_project.mcp.server order_status`

Build and search the shop knowledge index:

```bash
uv run python -m agent_project.knowledge.indexing
uv run python -m agent_project.knowledge.search "Do you ship to Switzerland?"
```

Indexing splits `knowledge/*.md` into one fragment per `##` section with the
source `file.md#heading-slug`, embeds them locally with FastEmbed
(`BAAI/bge-small-en-v1.5`, model cached in `.cache/fastembed/`) and saves
`.cache/knowledge_index.npz`. Search rebuilds the index when the documents
changed and prints the top fragments with cosine scores.

Evaluate retrieval on `eval/questions.yaml`:

```bash
uv run python -m agent_project.evaluation.retrieval
```

For every question with expected sources it checks whether one of them is in
the top 3 results, writes hit or miss for each question and the overall
hit@3 to `test_outputs/<timestamp>/retrieval.md`.

## Inbox UI

The UI shows every incoming email as its own thread and pauses each thread until
you decide on the proposed reply.

1. Install dependencies and put your OpenRouter key in `.env` (see Setup):

   ```bash
   uv sync
   ```

2. Build the knowledge index once (the first run downloads about 65 MB):

   ```bash
   uv run python -m agent_project.knowledge.indexing
   ```

3. Start the UI:

   ```bash
   uv run streamlit run src/agent_project/ui/app.py
   ```

   The browser opens at http://localhost:8501. Stop it with `Ctrl+C`.

4. In the sidebar, click an email under "Send an email in" to simulate it
   arriving. You can click several; a background worker handles them one at a
   time in `confirm` mode.
5. Click a thread to open it. The middle column shows the agent's steps and tool
   calls, the right column shows the customer's email and the proposed reply.
6. `[waiting]`: the agent proposes a reply. Edit it and press Send (writes a
   mock email to `sent/`), Close without reply, or tell the agent what to
   change and press Revise for a new proposal.
7. `[escalated]`: the agent could not answer and says what is missing. Write
   your decision and press Draft reply; the agent drafts a reply from it, which
   you then approve as in step 6. Or Close without reply. Your decisions go
   before new emails in the queue.

Thread statuses: `queued`, `running`, `waiting` (a reply to approve),
`escalated` (the agent needs your decision), `reply`,
`needs_info`, `no_reply`, `stopped`, `error: ...`. Every graph step is saved to
`.cache/checkpoints.sqlite`, so waiting threads survive a restart. Traces go to
`traces/<thread>.jsonl` and `.md`.

## Starter Code

The repository contains only:

- `src/agent_project/llm.py` — an OpenRouter client and a mock client. A live
  call returns the text, tool calls, finish reason, model, provider, latency,
  and token usage with cost. Requests time out after 60 seconds and replies are
  limited to 1,024 tokens. If a provider returns an empty reply instead of the
  model's answer, the client retries once on another provider.
  `image_part(path)` adds an image to a message;
- `src/agent_project/history/tracing.py` — a JSON Lines trace helper;
- `tests/test_setup.py` — setup checks;
- `data/` — approved project data;
- `traces/` — generated traces, ignored by Git; and
- `evidence/` — the traces and results you submit.

The agent loop, domain tools, state, retrieval, multimodal behavior, evaluation,
and safety controls are intentionally left for you to design and implement.

## Course Limits

- One model for all live work: `google/gemma-4-26b-a4b-it`.
- USD 2 per key for the whole course, enforced by OpenRouter.
- In your own code: at most 12 model steps and USD 0.10 per agent run.

## Working with the Course Model

- The model usually requests one tool call per turn. Tell it in the system
  prompt that independent calls may be requested together.
- For typed output, such as a plan or facts read from an image, offer one tool
  whose parameters are your Pydantic schema and validate its arguments. Keep
  `tool_choice` at its default, `"auto"`, and give lists a maximum length;
  free-form JSON output sometimes repeats itself until the token limit.
- Results vary between identical runs. Run your fixed evaluation set at least
  three times and report the worst run as well as the average.
- A typical agent run costs well under USD 0.01. Use the mock client in tests.
- Copy the traces you submit to `evidence/`. Check them first for keys,
  personal data, and absolute file paths.

## Commands

```bash
uv run pytest
uv run ruff check .
```

Use the assignments published on the course website as the source of truth.

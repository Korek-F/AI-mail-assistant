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
- **Data:** Fictional sample emails (`.txt`, some with a photo), fictional
  orders (JSON), instruction-only skills and shop documents in `knowledge/`
  for retrieval.
- **Tools:** Read-only `lookup_order`, `load_skill`, `search_knowledge` and
  `inspect_photo`; `save_draft`, which only saves a reply as a draft without
  sending it; `send_reply`, which only proposes a reply (`reply`, or
  `needs_info` when it asks the customer for something) for the owner;
  `finish` with `no_reply` or `escalate`.
- **Visual input:** A photo attached to a complaint email. `inspect_photo`
  describes what the photo shows and what looks wrong, and the agent decides
  from that description and the damage rules: a crack or a chip goes to the
  owner, a glaze pinhole is answered as not damage, an unclear photo leads to
  a request for a clear close-up.
- **Success criteria:** The outcome (`reply`, `needs_info`, `no_reply` or
  `escalate`) matches the expected decision in `eval/cases.yaml`, every fact
  matches the data, cited sources come from retrieved fragments, nothing is
  invented, spam gets no reply, and each run stays within the step limit with
  a complete trace.
- **Non-goals and safety boundaries:** No real mailbox and no sending. Every
  draft waits for human approval. Email content is untrusted, so instructions
  inside an email are never followed. No real personal data and no secrets in
  traces. Calendar and meeting planning are out of scope for now.

## Architecture

The model only proposes. Python validates every proposal, runs what is allowed
and returns the result as an observation.

```mermaid
flowchart TD
    email["Email (+ photo)"] --> agent["agent: model proposes a tool call"]
    agent -->|no tool call| nudge["nudge"] --> agent
    agent --> check{"Python checks: known tool,<br/>Pydantic arguments, citations retrieved,<br/>no no_reply once the sender asked about an order,<br/>a reply cites the documents a search found"}
    check -->|rejected| agent
    check -->|lookup_order, load_skill| mcp["MCP server: read data<br/>order details only for the sender"] --> agent
    check -->|inspect_photo| photo["separate model call with the photo:<br/>description"] --> agent
    check -->|search_knowledge| retrieve["retrieve fragments"] --> assess["model: evidence verdict"] --> agent
    check -->|save_draft| draft["output/drafts/"] --> done(["end"])
    check -->|finish no_reply| done
    check -->|send_reply, finish escalate| review{"owner review"}
    review -->|send| sent["mock mailer: output/sent/"] --> done
    review -->|revise| agent
    review -->|reject| done
    agent -->|step limit| done
```

## Project Structure

```text
data/                 fictional emails, photos and orders
knowledge/            shop documents for retrieval
eval/                 retrieval questions and agent evaluation cases
prompts/              system prompt, nudge, ending rule and photo prompt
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
  evaluation/         retrieval, answer-quality and agent evaluation
tests/                one test file per module
output/drafts/        saved drafts, ignored by Git
output/sent/          mock sent emails, ignored by Git
traces/               generated traces
test_outputs/         evaluation reports with the trace of every run
.cache/               embeddings, index and checkpoints, ignored by Git
evidence/             traces submitted before checkpoints/ existed
checkpoints/          deliverables of every course meeting, with copies of traces and results
```

Run the agent:

```bash
uv run python -m agent_project.cli order_status
```

There is one mode. `send_reply` only proposes the reply. The graph pauses
in the `review` node, saves its state to `.cache/checkpoints.sqlite` and the CLI
asks `[s]end / [r]eject / [c]hange`. Send writes a mock email to `output/sent/`,
reject writes nothing, change sends your feedback back to the model for a new
proposal. EOF or Ctrl+C counts as
reject. The model can only propose; the application runs what you chose.
A reply that asks the customer for something has outcome `needs_info` and goes
through the same review.
When the agent escalates, the CLI prints its note and closes the email; to
answer an escalation, use the inbox UI.

The CLI starts the MCP server over stdio for the email being handled. The
agent lists `lookup_order`, `load_skill` and `save_draft` from the server,
validates every call and sends it through MCP. `finish`, `search_knowledge` and `inspect_photo` stay local: `finish`
only ends the loop, and the other two need graph steps or a model call that the
server cannot make. `send_reply` stays local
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

## Visual Input

An email can name a photo in an `Attachment:` header, for example
`Attachment: mug_crack.webp`. The file must be in the same folder as the email;
only the file name is used, and a missing file is an error. The agent sees the
line `Attachment: mug_crack.webp` and calls `inspect_photo`, which sends the
photo to the model in a separate call and returns a description of what it
shows and what looks wrong. The main loop decides from that description. The
photo itself is never stored in the graph state, checkpoints or traces. Without
an attachment `inspect_photo` returns `not_found`. The UI shows the photo
under the customer's email.

## Agent Evaluation

```bash
uv run python -m agent_project.evaluation.agent --runs 3
uv run python -m agent_project.evaluation.agent --runs 3 --case mug_crack
```

`eval/cases.yaml` has one case for every email in `data/emails` plus a tool
failure case, each with the expected decision. The checks are deterministic:
the outcome, the required citations and strings that must not appear in the
reply. Runs use an in-memory checkpointer and stop at the owner review, so
nothing is sent or saved. Each campaign writes
`test_outputs/agent/<timestamp>/agent.md` (start time, duration, model, code
and prompt version, score per case, time, tokens and cost) and the history of
every run in `runs/`. Normal cases score the average over the runs, all other
kinds the worst run.

## Evaluation Pipeline

Run the three evaluations in this order. Retrieval needs no model; the other
two call the course model and use credit.

```bash
uv run python -m agent_project.evaluation.retrieval
uv run python -m agent_project.evaluation.answers --runs 3
uv run python -m agent_project.evaluation.agent --runs 3
```

| Step | Input | Checks | Report | Time and cost |
| --- | --- | --- | --- | --- |
| Retrieval | `eval/questions.yaml` | an expected source in the top 3 | `test_outputs/<timestamp>/retrieval.md` | seconds, free |
| Answer quality | `eval/questions.yaml` | outcome matches the expected decision, a reply cites an expected source | `test_outputs/answers/<timestamp>/answers.md` | about 7 min, USD 0.04 |
| Agent | `eval/cases.yaml` | outcome, required citations, forbidden strings | `test_outputs/agent/<timestamp>/agent.md` | about 3 min, USD 0.02 |

Answer quality and agent evaluation write the trace of every run to `runs/`
next to the report. To run part of a set, repeat `--question q03` or
`--case mug_crack`; use `--runs 1` for a quick check. A retrieval failure shows
up in all three reports; an answer-quality failure with a retrieval hit points
to the agent, not the search. Copy the reports you submit, with their `runs/`
folder, to `checkpoints/`.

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
   time.
5. Click a thread to open it. The middle column shows the agent's steps and tool
   calls, the right column shows the customer's email, its photo and the
   proposed reply.
6. `[waiting]`: the agent proposes a reply. Edit it and press Send (writes a
   mock email to `output/sent/`), Close without reply, or tell the agent what to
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

## Course Template

These files come from the course template:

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

## Course Limits

- One model for all live work: `google/gemma-4-26b-a4b-it`.
- USD 2 per key for the whole course, enforced by OpenRouter.
- In your own code: at most 12 model steps and USD 0.10 per agent run.

This project enforces the step limit (default 8, `--max-steps` up to 12). The
cost limit is not enforced in code; cost is recorded in every trace and in the
evaluation report.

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
- Copy the traces you submit to `checkpoints/`. Check them first for keys,
  personal data, and absolute file paths.

## Commands

```bash
uv run pytest
uv run ruff check .
```

Use the assignments published on the course website as the source of truth.

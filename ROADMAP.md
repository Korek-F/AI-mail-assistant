# Roadmap: Email Reply Assistant

## Project

A small online shop selling handmade ceramics receives customer emails. For one
email at a time, the agent reads it, decides what to check, observes the
results, and writes a reply draft for human approval. The agent never sends
anything.

## Principles

- Minimum code. Build only what the current stage needs.
- The simplest approach that is still safe and correct.
- The model decides; plain Python validates and executes.
- No LangChain, LangGraph or other agent frameworks before Stage 3.
- Files and folders are added only when a stage needs them.
- Course limits: `google/gemma-4-26b-a4b-it`, at most 12 model steps and
  USD 0.10 per run.

## Stage 1: Project Definition and Agent Loop

**Goal:** given a path to one `.txt` email, the agent chooses tools, observes
their results, and finishes with a draft.

**Usage:** `uv run python -m agent_project.cli path/to/email.txt`

**Email format:** `From:`, `To:`, `Subject:`, `Date:` headers, a blank line,
then the body. Sample emails are generated, not real.

**Data the agent can inspect:**

- `data/emails/*.txt`: sample emails
- `data/orders.json`: fictional orders
- `data/knowledge/*.md`: shipping, returns, product catalog
- `skills/*.md`: instruction-only skills; the system prompt lists each name with
  a one-line description

**Tools (read-only, passed as `tools` in the API):**

| Tool | Arguments | Result |
|---|---|---|
| `lookup_order` | `order_id: str` | `{ok, order}` or `{ok: false, error}` |
| `search_knowledge` | `query: str` | matching paragraphs with file names |
| `load_skill` | `name` from an allowlist | skill instructions |
| `finish` | `outcome: reply / needs_info / no_reply`, `reply`, `note` | ends the loop |

**Loop:**

1. Send the system prompt and the email, marked as untrusted content.
2. The model requests a tool.
3. Code checks the tool name and validates arguments with Pydantic. Errors are
   returned to the model as observations.
4. Code runs the tool and appends the result.
5. Repeat until `finish`, a clear error, the step limit or the cost limit.

**Output:** on `finish`, code writes `output/<outcome>/<email-name>.txt` with
the original email, the draft reply and the agent note. An existing output file
is never overwritten.

**Trace:** one JSONL file per run in `traces/`, written with `append_trace`.
Each step records model, provider, tokens, cost, latency, tool call, arguments,
and result or error. Submitted traces are copied to `evidence/`.

**Tests (MockClient only):**

- unknown tool and invalid arguments are rejected
- happy path writes the draft to `output/reply/`
- the step limit stops the run with an error
- a skill name outside the allowlist is rejected
- an existing output file is not overwritten

**Checkpoint demo:**

- Success: order status email → `lookup_order` → `load_skill` → `finish`
- Failure: a complex email run with a low step limit stops at the limit

**README:** fill in the Project Brief.

## Next Stages

- **Stage 2: Tools and MCP.** Reversible write tool `save_draft` with state and
  result checks. Sensitive mock tool `send_reply` that writes only to `sent/`
  after confirmation in the CLI, never real SMTP. One shared policy check for
  permission, arguments and confirmation. A local MCP server exposes at least
  two of the same functions.
- **Stage 3: RAG and LangGraph.** Knowledge documents split into fragments with
  source names, local FastEmbed embeddings cached in `.cache/`, and the loop
  rewritten as a LangGraph graph: answer, search again, other tool, ask user,
  missing evidence. Code checks that citations come only from retrieved
  fragments. Optionally, past emails are indexed with a sender filter.
- **Stage 4: Visual input and safety.** A complaint email with a product photo.
  The model returns one structured action validated with Pydantic; only approved
  actions run in a sandbox. Tests cover unclear images and prompt injection.
- **Stage 5: Final presentation.** One claim, architecture, a representative
  run, an evaluation set run at least three times, one failure with its safety
  control, cost from traces and a release decision.
- **After the course:** a 20-minute orchestrator, a real mailbox adapter,
  calendar tools and selective auto-send.

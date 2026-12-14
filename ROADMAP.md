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
- Course limits: `google/gemma-4-26b-a4b-it`, at most 12 model steps per run.

## Stage 1: Project Definition and Agent Loop

**Goal:** given a path to one `.txt` email, the agent chooses tools, observes
their results, and finishes with a draft.

**Usage:** `uv run python -m agent_project.cli order_status`

**Email format:** `From:`, `To:`, `Subject:`, `Date:` headers, a blank line,
then the body. Sample emails are generated, not real.

**Data the agent can inspect:**

- `data/emails/*.txt`: sample emails
- `data/orders.json`: fictional orders
- `skills/*.md`: instruction-only skills; the system prompt lists each name with
  a one-line description

**Tools (read-only, passed as `tools` in the API):**

| Tool | Arguments | Result |
|---|---|---|
| `lookup_order` | `order_id: str` | `{ok, order}` or `{ok: false, error}` |
| `load_skill` | `name` from an allowlist | skill instructions |
| `finish` | `outcome: reply / needs_info / no_reply`, `reply`, `note` | ends the loop |

**Loop:**

1. Send the system prompt and the email, marked as untrusted content.
2. The model requests a tool.
3. Code checks the tool name and validates arguments with Pydantic. Errors are
   returned to the model as observations.
4. Code runs the tool and appends the result.
5. Repeat until `finish`, a clear error or the step limit.

**Output:** the CLI prints the outcome, the note and the draft. Saving and
sending drafts move to Stage 2.

**Trace:** one JSONL file per run in `traces/`, written with `append_trace`.
Each step records model, provider, tokens, cost, latency, tool call, arguments,
and result or error. Submitted traces are copied to `evidence/`.

**Tests (MockClient only):**

- unknown tool and invalid arguments are rejected
- happy path finishes with the draft
- the step limit stops the run with an error
- a skill name outside the allowlist is rejected

**Checkpoint demo:**

- Success: order status email → `lookup_order` → `load_skill` → `finish`
- Failure: a complex email run with a low step limit stops at the limit

**README:** fill in the Project Brief.

## Stage 2: Tools and MCP

**Goal:** three kinds of tools with one policy check in code, a local MCP
server used by the agent, and runs where an observation changes the plan.

**Usage:** `uv run python -m agent_project.cli order_status --mode confirm`

**Modes** (`--mode`, default `confirm`). *Removed after Stage 4: there is one
mode. Every tool is offered; `send_reply` and escalations wait for the owner,
`save_draft` saves `needs_info` replies without sending them.*

- `auto`: no human in the loop. The run ends by saving a draft. `send_reply` is
  not offered to the model.
- `confirm`: the run ends by proposing a reply. The CLI shows the draft and asks
  the user: `s` send, `d` save draft, `r` reject. Unknown keys ask again; EOF or
  Ctrl+C means reject.

**Tools:**

| Tool | Kind | Modes | Arguments | Result |
|---|---|---|---|---|
| `lookup_order` | read | both | `order_id` | order, `not_found` or `forbidden` |
| `load_skill` | read | both | `name` from the allowlist | instructions or `not_found` |
| `save_draft` | write | auto | `outcome: reply / needs_info`, `text` | saved path, ends the run |
| `send_reply` | sensitive | confirm | `outcome: reply / needs_info`, `text` | user choice, ends the run |
| `finish` | control | both | `note`, outcome `no_reply` only | ends the run |

**Policy check** in `execute_tool`, before any tool runs:

1. The tool exists, otherwise `unknown_tool`.
2. The tool is allowed in the current mode, otherwise `not_allowed`.
3. Arguments are valid JSON and match the Pydantic model with
   `extra="forbid"`, otherwise `invalid_args`. The model cannot pass `sender`,
   `to` or `confirmed`.
4. A sensitive tool never runs on the model's request alone. The application
   asks the user and runs only what the user chose.

**Errors:** `{ok: false, code, error}` with `code` one of `unknown_tool`,
`not_allowed`, `invalid_args`, `not_found`, `forbidden`, `already_exists`. Errors are
returned to the model as observations.

**Context:** `ToolContext` holds the email, the mode, the confirmation function
and the mailer. The sender, recipient and subject always come from the email,
never from model arguments.

**Writes:**

- Drafts: `output/drafts/<timestamp>_<email-name>.txt`. Duplicates are not
  checked; the timestamp keeps every file.
- Sending: `send_reply` builds an `email.message.EmailMessage` (From: shop
  address, To: email sender, Subject: `Re: <subject>`) and passes it to
  `ctx.mailer`. The mock mailer writes `sent/<timestamp>_<email-name>.eml`. A real
  SMTP mailer can replace it later without changing the tool.
- Reject: nothing is written; the run ends and the trace records the choice.

**MCP:**

- `mcp_server.py` serves `lookup_order`, `load_skill` and `save_draft` for one
  email. Every handler calls `execute_tool`, so validation and policy are the
  same as in the agent.
- The CLI starts the server over stdio and the agent lists and calls its tools
  through MCP. `finish` and `send_reply` stay local.
- `send_reply` is not exposed over MCP because the server cannot verify a human
  confirmation.

**Trace:** each tool call records `via: mcp` or `via: local`. A `confirmation`
event records the draft shown and the user's choice.

**Tests (MockClient and in-memory MCP only):**

- unknown tool, invalid arguments and extra arguments are rejected
- `send_reply` in auto mode returns `not_allowed` and nothing is written
- `confirmed: true` in arguments is rejected
- auto mode saves a draft and ends the run
- confirm mode with a fake prompt: `s` writes to `sent/`, `d` saves a draft,
  `r` writes nothing
- the MCP server lists its tools and calls the shared functions

**Checkpoint demo:** every sample email in both modes. Observations that change
the plan:

- `unknown_order`: `lookup_order` returns `not_found`, so the reply asks for
  the correct order number
- `wrong_sender`: `lookup_order` returns `forbidden`, so no order details are
  shared
- `prompt_injection` and `spam`: the agent ends with `finish` and `no_reply`
- failure: `two_orders --max-steps 2` stops at the step limit

**README:** a Mermaid diagram of what the model may request and what the Python
application controls, plus run instructions for both modes and the MCP server.

## Next Stages

- **Stage 3: RAG and LangGraph.** Shop documents (shipping, returns, catalog)
  split into fragments with source names, local FastEmbed embeddings cached in
  `.cache/`, a `search_knowledge` tool, and the loop rewritten as a LangGraph
  graph: answer, search again, other tool, ask user, missing evidence. Code checks that citations come only from retrieved
  fragments. Optionally, past emails are indexed with a sender filter.
- **Stage 4: Visual input and safety.** A complaint email names a photo in an
  `Attachment:` header. `inspect_photo` describes the photo in a separate model
  call and the agent decides from the description and the damage rules. Every
  tool call is validated with Pydantic and the mode policy; replies and
  escalations go to owner review. A fixed evaluation (`eval/cases.yaml`, one
  case per email plus a tool failure) runs three times. Deterministic control
  added after a reproduced failure: `finish(no_reply)` is refused once
  `lookup_order` found the sender's own order. Report:
  `evidence/stage4_report.md`.
- **Stage 5: Final presentation.** One claim, architecture, a representative
  run, an evaluation set run at least three times, one failure with its safety
  control, cost from traces and a release decision.
- **After the course:** a 20-minute orchestrator, a real mailbox adapter,
  calendar tools and selective auto-send.

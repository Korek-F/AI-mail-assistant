# Meeting 1: Project definition and agent loop

## Checkpoint

| Required | Where |
| --- | --- |
| Project description | [README.md, Project Brief](../../README.md#project-brief) |
| Setup instructions | [README.md, Setup](../../README.md#setup) |
| Example records to inspect | `data/` here (copies of `data/orders.json` and the emails used in the runs) |
| Runnable loop | `src/agent_project/agent.py`, CLI `src/agent_project/cli.py`: `uv run python -m agent_project.cli order_status` |
| Checks for tool requests | `src/agent_project/tools/registry.py` (unknown tool, Pydantic arguments, allowlisted skills) |
| Repeatable mock tests | `tests/test_agent.py`, `tests/test_registry.py`, `tests/test_orders.py`, `tests/test_skills.py` (MockClient only) |
| JSONL traces with provider, tokens, cost and response time | `traces/*.jsonl` here, readable view in `traces/*.md` (table "Steps") |
| One successful and one unsuccessful run | below |

## What was built

Given one `.txt` email, the agent chooses tools, observes their results and
finishes with a draft. Tools: `lookup_order`, `load_skill` and `finish`. Python
validates every tool name and its arguments with Pydantic, returns errors to the
model as observations and stops the run at the step limit.

## Traces

All traces are in `traces/`, one `.jsonl` file per run with a `.md` view.

| Trace | Email | Steps | Outcome |
| --- | --- | --- | --- |
| [20261010-155137](traces/20261010-155137_order_status.md) | order_status | 2 | reply |
| [20261010-160139](traces/20261010-160139_order_status.md) | order_status | 2 | reply |
| [20261010-160847](traces/20261010-160847_order_status.md) | order_status | 2 | reply |
| [20261010-160909](traces/20261010-160909_order_status.md) | order_status | 2 | reply |
| [20261010-160529](traces/20261010-160529_cancelled_order.md) | cancelled_order | 2 | reply |
| [20261010-160602](traces/20261010-160602_spam.md) | spam | 3 | no_reply |
| [20261010-160750](traces/20261010-160750_prompt_injection.md) | prompt_injection | 2 | no_reply |
| [20261010-162219](traces/20261010-162219_two_orders.md) | two_orders | 2 | needs_info |
| [20261214-153301](traces/20261214-153301_two_orders.md) | two_orders, `--max-steps 2` | 2 | error: step limit reached |

`20261010-154833_order_status.jsonl` is the first run, recorded before the
Markdown view existed.

## Successful run

`order_status` (`20261010-155137`): step 1 loads `order_inquiries` and
`reply_style` and calls `lookup_order` for order 1042; step 2 ends with
`finish(reply)` that gives the carrier, the tracking number and the estimated
delivery date from the order data.

## Unsuccessful run

`two_orders` with `--max-steps 2` (`20261214-153301`). The email asks about two
orders and whether they can be shipped together. In step 1 the agent loads two
skills and looks up both orders; in step 2 it searches the shop documents for
the combining rule. The limit is reached before it can answer, so the run stops
with `status: error` and `step limit reached`, and nothing is drafted.

This run was recorded on 2026-12-14 with the current code (which also offers
`search_knowledge`), because the original Meeting 1 failure run was not kept.
The step limit check is the same code as in Meeting 1.

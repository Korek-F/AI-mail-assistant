# Meeting 1: Agent loop

The agent reads one email, chooses tools (`lookup_order`, `load_skill`,
`finish`), sees their results and stops at `finish`, a clear error or the step
limit.

| Required | Where |
| --- | --- |
| Project description, setup | [README.md](../../README.md#project-brief) |
| Example data | `data/` |
| Loop | `src/agent_project/agent.py`, run: `uv run python -m agent_project.cli order_status` |
| Checks for tool requests | `src/agent_project/tools/registry.py` |
| Mock tests | `tests/test_agent.py`, `tests/test_registry.py` |
| JSONL traces (provider, tokens, cost, time) | `traces/` |

## Runs

- **Success:** [order_status](traces/20261010-155137_order_status.md): looks up
  order 1042, replies with carrier, tracking number and delivery date.
- **Failure:** [two_orders, `--max-steps 2`](traces/20261214-153301_two_orders.md):
  looks up both orders, searches the documents, stops with
  `step limit reached`. Recorded on 2026-12-14 with the current code.

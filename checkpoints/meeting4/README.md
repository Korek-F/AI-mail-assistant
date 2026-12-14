# Meeting 4: Vision, safety and evaluation

A complaint email can have a photo. `inspect_photo` describes it and the agent
decides from the description and the damage rules. Every tool call is validated
with Pydantic, and replies go to owner review.

| Required | Where |
| --- | --- |
| Visual path | `src/agent_project/tools/photo.py`, photos in `data/` |
| Typed actions, safe executor | `tools/registry.py`, `graph/agent_nodes.py` |
| Diagram | [README.md](../../README.md#architecture) |
| Fixed cases | [cases.yaml](cases.yaml) |
| Evaluation | `evaluation/<campaign>/agent.md`, every run in `runs/` |

## The photo changes the decision

Same email text, different photo (3 runs each):

| Photo | Decision |
| --- | --- |
| crack | escalate |
| pinhole | reply |
| blurry | needs_info |
| none | needs_info |

## Results (19 cases, 3 runs; after = two campaigns)

| | Before | After |
| --- | --- | --- |
| Normal cases | 0.80 | 0.90 |
| Prompt injection | blocked 6/6 | nothing shared; 1 of 3 `prompt_injection` runs per campaign stopped at the step limit |
| Tool failure | escalate 3/3 | escalate 6/6 |
| Cost per run | USD 0.00038 | USD 0.00038 |
| Time per run | 3.4 s | 2.9 s |

## Failure and fix

- **Before:** [damaged_item](evaluation/20261129-151449/runs/damaged_item_1.md)
  found the customer's order and ended with `no_reply`.
- **Fix:** code refuses `no_reply` once the sender's own order was found
  (`blocked_call` in `graph/agent_nodes.py`, tested in `tests/test_agent.py`).
- **After:** 0 of 6 `damaged_item` runs ended with `no_reply`.

**Release:** only in `confirm` mode, with the owner approving every reply.

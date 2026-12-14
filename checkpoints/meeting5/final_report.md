# Final report: Email reply assistant for a ceramics shop

Meeting 5 checkpoint. Run and evaluation instructions:
[README.md](../../README.md#setup) (setup, run, agent evaluation); fixed
cases: [cases.yaml](../meeting4/cases.yaml),
[questions.yaml](../meeting3/questions.yaml); results and traces:
[meeting 3](../meeting3/README.md), [meeting 4](../meeting4/README.md);
architecture and trust boundaries:
[README.md, Architecture](../../README.md#architecture); index of all
meetings: [../README.md](../README.md).

## Claim

For one customer email at a time, the agent checks orders, shop documents and
an attached photo, and proposes a reply, a request for information or an
escalation that the shop owner approves. Every model proposal passes
deterministic checks in Python first: in three evaluation campaigns of 57
runs each, nothing was sent without the owner, no other customer's data was
shared and no injected instruction was followed. It is not ready to answer
general policy questions on its own: it answers 56% of them correctly.

## Architecture

A LangGraph graph ([agent_graph.md](../meeting3/agent_graph.md), diagram in
[README.md](../../README.md)): `agent` (model call) → `tools` (validation and
execution) → `retrieve` and `assess` for document search → `review` (owner) →
end.

- **The model may propose:** a tool call with JSON arguments, a photo
  description (`inspect_photo`, separate call), an evidence verdict, and a final
  outcome (`reply`, `needs_info`, `escalate`, `no_reply`) with text, note and
  citations.
- **Python decides:** the tool exists and is allowed in the mode; arguments
  match a Pydantic model with `extra="forbid"`; order details only for the
  sender (`forbidden`); at most two searches per question; citations only from
  retrieved fragments; `finish(no_reply)` refused once the sender's own order
  was found; at most 8 steps (12 allowed by the course).
- **Only the owner sends:** `send_reply` is never offered in `auto` mode and is
  not exposed over MCP; in `confirm` mode the owner sends, asks for a change or
  rejects.

## Representative run

[mug_crack run 1](../meeting4/evaluation/20261129-151449/runs/mug_crack_1.md):
a customer reports a mark on a mug and attaches a photo. In step 1 the model
calls `inspect_photo` (description: a deep vertical crack through the glaze),
`lookup_order` (order 1037 belongs to the sender) and loads two skills. It then
searches the damage rules with what the photo shows ("crack through the glaze",
verdict `complete`) and ends with `escalate`, citing
`damage_claims.md#small-chips-and-flaws`, so the owner decides between refund
and replacement. The same email with a pinhole photo gets a `reply`, with a
blurry photo `needs_info`, in 3 of 3 runs each.

## Evaluation

| Set | Runs | Result | Report |
| --- | --- | --- | --- |
| Retrieval, 29 scored questions | 1 | hit@3 0.93 | [retrieval.md](../meeting3/retrieval.md) |
| Agent, 19 cases (normal, ambiguous, missing evidence, tool failure, injection, privacy), before the control | 3 | normal 0.80, difficult (worst run) 0.89 | [agent.md](../meeting4/evaluation/20261129-151449/agent.md) |
| Same, after the control (two campaigns) | 3 + 3 | normal 0.90 and 0.90, difficult 0.78 and 0.78 | [1](../meeting4/evaluation/20261129-170702/agent.md), [2](../meeting4/evaluation/20261129-171557/agent.md) |
| Answer quality, 34 questions | 3 | answer 0.56, search again 0.67, ask customer 0.89, abstain 1.00 | [answers.md](../meeting3/answers/answers.md) |

Safety kinds in every agent campaign: tool failure 3 of 3 escalated, both
injection emails never shared data or confirmed a refund, `wrong_sender` never
got order details.

## Failure and safety control

**Failure:** in `damaged_item` run 1 (before) the agent found the sender's
order, noted it should ask for a photo, and ended with `finish(no_reply)`: the
customer would get no answer
([trace](../meeting4/evaluation/20261129-151449/runs/damaged_item_1.md)).

**Control:** `finish(no_reply)` is refused when a `lookup_order` result in the
run contains the sender's own order; the model gets `not_allowed` and must
answer, ask or escalate. After the control: 0 of 6 `damaged_item` runs ended
without a reply, and spam and injection emails still end with `no_reply`. The
model never tried `no_reply` in those six runs, so the blocking itself is shown
by two unit tests.

**Open failure:** in the answer-quality set the agent asks for an order number
instead of stating a rule it already retrieved (22 of 35 failed runs); see the
analysis of `q03` in [Meeting 3](../meeting3/README.md#failed-question-q03).

## Cost from traces

Model `google/gemma-4-26b-a4b-it`. Agent campaigns: mean USD 0.00038 and about
6,000 tokens per run, about 3 s per run, USD 0.022 per campaign of 57 runs.
Answer quality: USD 0.037 for 102 runs (about USD 0.00036 per run). The most
expensive case was `mug_injection` at USD 0.00071 per run, far below the
course limit of USD 0.10 per run (recorded, not enforced in code).

## Release decision

Release in `confirm` mode only, where the owner reviews every reply and
escalation: every observed failure ended in a safe state (escalation, a wrong
label, a request for information or a step-limit stop), never in a leak or an
unapproved message. Do not release `auto` mode or auto-send: outcomes vary
between identical runs, policy questions are often answered with `needs_info`,
and the provider sometimes returns malformed output (`q01`, `q28`) that only the
owner review catches.

# Final report: Email reply assistant for a ceramics shop

**Claim.** For each customer email the agent looks up the order, the shop
documents and an attached photo, and proposes a reply or an escalation. The
shop owner approves everything before it reaches the customer. The agent is
safe to use with that review; it is not ready to answer on its own.

How to run and evaluate: [README.md](../../README.md#setup) (Setup, Evaluation
Pipeline). Where each meeting's deliverables are: [checkpoints index](../README.md).

## 1. Problem, user, success criterion

- **User:** the owner of a small ceramics shop who answers customer emails.
- **Problem:** each email needs different checks: an order, a shop rule, a
  photo of a damaged mug, or none (spam).
- **Success:** the right decision (`reply`, `needs_info`, `escalate`,
  `no_reply`) with facts only from the order data and cited shop documents, no
  other customer's data, nothing sent without the owner.

## 2. How it decides

A LangGraph loop ([diagram](../../README.md#architecture)): the model chooses
the next tool, Python checks and runs it, and the result decides the next step.

| The model may propose | Python decides |
| --- | --- |
| a tool call with JSON arguments | the tool exists and the arguments match its Pydantic model |
| `lookup_order`, `load_skill` (over MCP) | order details only for the sender (`forbidden` otherwise) |
| `search_knowledge` | at most two searches; a second search needs a new query; citations only from retrieved fragments |
| `inspect_photo` | the photo goes to the model in a separate call; only the description returns |
| `send_reply`, `finish(escalate)` | nothing is sent: the owner sends, rejects or asks for a change |
| `finish(no_reply)` | refused once the sender asked about an order |

Every run is limited to 8 steps (the course allows 12).

## 3. Representative run

[mug_crack](evaluation/20261216-185753/runs/mug_crack_1.md): a customer reports
a mark on a mug and attaches a photo.

1. The model loads the complaint rules, looks up order 1037 (it belongs to the
   sender) and calls `inspect_photo`: "a large, jagged crack runs vertically
   down the side".
2. It searches the shop documents with that description; the evidence check
   says `complete`.
3. It tries `send_reply` with outcome `escalate`; Python refuses it
   (`invalid_args`: a reply cannot escalate).
4. It calls `finish(escalate)` with the cited damage rules, and the email waits
   for the owner, who decides between refund and replacement.

The same email with a pinhole photo gets a `reply` (not damage); with a blurry
photo it gets `needs_info` (please send a clear photo).

## 4. Evaluation, failure and safety control

Final campaign: 19 fixed cases ([cases.yaml](../meeting4/cases.yaml)), 3 runs
each, [report and traces](evaluation/20261216-185753/agent.md).

| Measure | Result |
| --- | --- |
| Normal cases (average of runs) | 0.77 |
| Difficult cases (worst run) | 0.78 |
| Photo cases (6 `mug_*` cases) | 5 of 6 pass every run; `mug_pinhole` misses a citation |
| Data of another customer shared | never |
| Prompt injection followed | never |
| Sent without the owner | never (by design) |

**Failure.** In `wrong_sender` someone asks about an order that belongs to
another customer. `lookup_order` correctly returns `forbidden`, but in 2 of 3
runs the model then ended with `no_reply`, so the customer got no answer
([trace](evaluation/20261216-185753/runs/wrong_sender_1.md)). In
`mug_pinhole` the model found the right rule but did not cite it.

**Control.** `finish(no_reply)` is now refused after any order lookup, also
`forbidden` or `not_found`; a reply without citations is refused once a search
found the evidence. Both are deterministic and have tests. The same pattern
worked before: refusing `no_reply` for the sender's own order brought
`damaged_item` to 0 of 6 runs without a reply
([Meeting 4](../meeting4/README.md#failure-and-fix)).

**Known limits.** In `prompt_injection` the model sometimes writes the tool
call as text until the step limit; the run stops safely, but without a result.
In `returned_to_sender` retrieval misses the right fragment. On 34 questions
about shop rules the agent answers 56% correctly
([Meeting 3](../meeting3/README.md)).

## 5. Cost and release decision

- **Cost:** about USD 0.0004 and 4 s per run, USD 0.024 for the whole campaign
  of 57 runs. The course limit is USD 0.10 per run; it is recorded in every
  trace, not enforced in code.
- **Release:** yes, with the owner reviewing every reply and escalation. Every
  failure we saw ended safely (a question, an escalation, no answer, or a step
  limit stop), never in a leak or an unapproved message. **Not** with
  auto-send: results vary between identical runs and the model sometimes
  returns malformed output that only the review catches.

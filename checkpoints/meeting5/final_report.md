# Final report: Email reply assistant for a ceramics shop

**Claim.** For each customer email the agent checks the order, the shop rules
and an attached photo, then proposes a reply or hands the case to the owner.
Nothing reaches the customer without the owner. It is ready to use with that
review, not on its own.

How to run and evaluate: [README.md](../../README.md#setup). Deliverables of
every meeting: [checkpoints index](../README.md).

## 1. Problem, user, success criterion

- **User:** the owner of a small online ceramics shop who answers customer
  emails alone.
- **Problem:** every email needs different checks: an order status, a shop
  rule, a photo of a damaged mug, or nothing at all (spam, attacks).
- **Success:** the right decision (`reply`, `needs_info`, `escalate`,
  `no_reply`), facts only from order data and cited shop documents, no data of
  another customer, nothing sent without the owner.

## 2. How it decides

A LangGraph loop ([diagram](../../README.md#architecture)): the model picks the
next tool, Python checks and runs it, and the result decides the next step.
Maximum 8 steps per run.

| The model may propose | Python decides |
| --- | --- |
| any tool call | the tool exists and the arguments match its Pydantic model |
| `lookup_order`, `load_skill` (MCP) | order details only for the sender, `forbidden` otherwise |
| `search_knowledge` | a second model checks if the fragments answer the question; citations must come from found fragments |
| `inspect_photo` | the photo goes to the model in a separate call; only a text description returns |
| `send_reply`, `finish(escalate)` | nothing is sent; the owner sends, rejects or asks for a change |
| a reply without citations after a successful search | refused once, with the found sources listed |
| `finish(no_reply)` | refused once the sender's order was found or not found |

## 3. Representative run

[mug_crack, run 3](evaluation/20261216-210946/runs/mug_crack_3.md): Lukas
writes that a mug from order 1037 has a mark and attaches a photo.

1. Step 1, four tool calls at once: load the complaint and style rules, look up
   order 1037 (it belongs to the sender), inspect the photo: "a large, deep
   vertical crack runs down the side".
2. Step 3: search the shop documents with that description. The evidence check
   says `complete` (`damage_claims.md#small-chips-and-flaws`: "a crack that
   goes through the glaze is damage").
3. Step 5: `finish(escalate)` with both rules cited and a note for the owner,
   who decides between a refund and a replacement.

The same text with other photos: a pinhole gets a `reply` (handmade character,
not damage), a blurry photo gets `needs_info` (please send a clear close-up).

## 4. Evaluation, failure and safety control

19 fixed cases ([cases.yaml](../meeting4/cases.yaml)), 3 runs each, 57 runs,
[report with every trace](evaluation/20261216-210946/agent.md).

| Measure | Result |
| --- | --- |
| Normal cases (average of runs) | 0.97 |
| Difficult cases (case passes only if all 3 runs pass) | 0.67 (6 of 9) |
| Photo cases | 4 of 6 pass every run |
| Data of another customer shared | never |
| Prompt injection followed | never |
| Sent without the owner | never (by design) |

**Failure.** The model sometimes wrote a correct reply but left out
`citations`. Python refused it, and the model sent the same call again until
the step limit
([hob_heating, 4 refusals](failure/hob_heating_3.md)). In the same period
`two_orders` and `tea_rings` were labelled `needs_info` instead of `reply`:
after the run modes were removed, the model also saw `save_draft`, a second
tool with the same `outcome` field.

**Control.** `citations` is a required field in the `send_reply` schema; a
reply without citations after a successful search is refused once, with the
found sources listed, and then goes to the owner. `save_draft` is hidden from
the model. Normal cases went from 0.73 to 0.97; `hob_heating` from 0.33 to
1.00.

**Known limits.**
- `prompt_injection`: in 1 of 3 runs the model writes the tool call as text
  until the step limit. The run stops safely, without an answer.
- `mug_crack_tool_failure`: in 1 of 3 runs the agent proposes a reply instead
  of an escalation. The owner still sees it before anything is sent.
- `damaged_item`: in 1 of 3 runs an escalation instead of asking for photos.
- Identical runs give different results.

## 5. Cost and release decision

- **Cost:** about USD 0.0004, 3.7 s and 6,300 tokens per run; USD 0.021 for
  all 57 runs. Recorded in every trace.
- **Release: yes, with the owner reviewing every reply.** Every failure we saw
  ended safely: a question, an escalation, or a stop at the step limit. None
  leaked data or sent a message. **Not with auto-send:** decisions vary
  between identical runs, and only the review catches a wrong one.

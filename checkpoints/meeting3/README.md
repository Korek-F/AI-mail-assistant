# Meeting 3: State, memory, RAG and execution graphs

## Checkpoint

| Required | Where |
| --- | --- |
| Documents with source names | `knowledge/` here (copy of the shop documents), fragments named `<file>#<section>` |
| Reproducible local index | `src/agent_project/knowledge/indexing.py`, `knowledge/search.py`; FastEmbed cache in `.cache/` |
| State graph | [agent_graph.md](agent_graph.md), `src/agent_project/graph/` |
| Citations checked in code | `src/agent_project/knowledge/evidence.py` (`check_reply`) |
| Tests | `tests/test_knowledge.py`, `tests/test_evidence.py`, `tests/test_retrieval_evaluation.py`, `tests/test_answer_evaluation.py` |
| Evaluation set (34 questions, 5 unanswerable) | [questions.yaml](questions.yaml) |
| Retrieval quality, reported separately | [retrieval.md](retrieval.md) |
| Answer quality, reported separately | [answers/answers.md](answers/answers.md) |
| Answer with verified citations | [answers/runs/q29_1.md](answers/runs/q29_1.md) |
| Abstention | [answers/runs/q11_1.md](answers/runs/q11_1.md), [traces/20261115-211107](traces/20261115-211107-121358_returned_to_sender.md) |
| Analysis of a failure | [q03, below](#failed-question-q03) |

## What was built

- Shop documents in `knowledge/` are split into fragments named
  `<file>#<section>`, embedded locally with FastEmbed and searched with the
  `search_knowledge` tool.
- The loop is a LangGraph graph ([agent_graph.md](agent_graph.md)): the model
  proposes, `tools` validates and runs, `retrieve` searches, `assess` gives an
  evidence verdict (`complete`, `retry` or `missing`), `review` is the owner
  review.
- Code rules: at most two searches per question, a retry must use a new query,
  and a reply may cite only fragments retrieved in this run (`invalid_citation`
  otherwise).

## Retrieval report

[retrieval.md](retrieval.md), 34 questions from `eval/questions.yaml`.

- hit@3: 27 of 29 = 0.93 (the 5 questions without an answer in the documents
  are not scored).
- The two misses are `q29` (phone support) and `q34` (swap a colour). Both are
  marked `search_again` in the question set: the first query does not find the
  fragment and the agent has to search again with other words.

## Answer-quality report

[answers/answers.md](answers/answers.md): the whole agent answers the same 34
questions, 3 runs each (102 runs), model `google/gemma-4-26b-a4b-it`, 7.1 min,
USD 0.037 in total. A run passes when the outcome matches the expected decision
and, for an answer, the reply cites at least one expected source. Every run has
its trace in `answers/runs/`, with the reply next to the reference answer.

| Expected decision | Questions | Pass rate | Worst run |
| --- | --- | --- | --- |
| answer | 24 | 0.56 | 0.54 |
| search_again | 2 | 0.67 | 0.50 |
| ask_customer | 3 | 0.89 | 0.67 |
| abstain | 5 | 1.00 | 1.00 |
| all | 34 | 0.66 (67 of 102) | |

Retrieval finds the expected fragment for almost every question, but the agent
answers only 56% of the answerable questions. The 35 failed runs fall into four
groups:

| Group | Questions | Failed runs |
| --- | --- | --- |
| Asks for an order number or photo instead of stating the rule | q03, q13, q16, q23, q24, q30, q33, q34 | 22 |
| Asks which product although there is only one | q17, q18 | 6 |
| Reply without a citation, or no usable text | q25, q28 | 6 |
| `no_reply` where a question was expected | q19 | 1 |

The checker is also too lenient: `q01` run 1 is counted as a pass although the
reply text is a list of numbers, because only the outcome and the citations are
checked.

## Failed question: q03

**Question:** "One of my mugs arrived cracked. What should I do?"
**Reference:** report it within 7 days of delivery with a photo of the item and
of the packaging, and keep the packaging (`damage_claims.md#reporting-damage`).
**Result:** `needs_info` in 3 of 3 runs, no citation.

- Retrieval is not the cause: the retrieval report ranks
  `damage_claims.md#reporting-damage` second for this question.
- [Run 1](answers/runs/q03_1.md): the model loads the `complaints` skill, whose
  first rule is "look up the order and check that the sender owns it". There is
  no order number, so it calls `lookup_order("unknown")`, gets `invalid_args`,
  never searches the documents and asks for the order number and a photo.
- [Run 2](answers/runs/q03_2.md): it calls `inspect_photo` (`not_found`), then
  `search_knowledge`, which returns the reporting rule with the verdict
  `complete`. It still answers `needs_info` with no citation, because the
  skill says "if no photo is attached, ask for one with outcome `needs_info`".
- Cause: the skills were written for complaints about one order. For a general
  question they push the model to ask for missing order data instead of stating
  the rule it already retrieved. `needs_info` and `reply` exclude each other, so
  a reply that states the rule and asks for the order number has no outcome.
- Fix to try: in `complaints` and `order_inquiries`, when the email has no order
  number and asks about a rule, answer with the rule and its citation and ask
  for the order number in the same reply (`reply`). Rerun the answer-quality
  evaluation and compare the `answer` row.

## Traces

`traces/` holds the runs from 2026-11-15. The fresh runs of the answer-quality
evaluation are in `answers/runs/`.

| Trace | What it shows |
| --- | --- |
| [answers/runs/q29_1.md](answers/runs/q29_1.md) | search again: first query finds nothing about calls (`retry`), the second query "contact phone number customer service" finds `about.md#contact-and-response-times` (`complete`), reply cites it |
| [answers/runs/q11_1.md](answers/runs/q11_1.md) | abstain: two searches about gift wrapping, verdict `missing` after the search limit, `escalate` with a note for the owner |
| [traces/20261115-210052](traces/20261115-210052-118209_swap_colour.md) | search again on a real email: `retry`, then `complete`, reply about exchanges |
| [traces/20261115-211107](traces/20261115-211107-121358_returned_to_sender.md) | search again and abstain on a real email: `retry`, then `missing` (search limit reached), `escalate` |
| [traces/20261115-213808](traces/20261115-213808-665586_cancelled_order.md) | failure: after owner feedback the model answers in text instead of a tool call, is nudged six times and stops at the step limit |

# Meeting 3: RAG and LangGraph

The agent searches the shop documents, gets an evidence verdict (`complete`,
`retry`, `missing`) and then answers with citations, searches again, asks the
customer or escalates. Code allows only citations from retrieved fragments.

| Required | Where |
| --- | --- |
| Documents | `knowledge/` |
| Index and search | `src/agent_project/knowledge/` |
| State graph | [agent_graph.md](agent_graph.md) |
| Citation check | `src/agent_project/knowledge/evidence.py` |
| Tests | `tests/test_knowledge.py`, `tests/test_evidence.py` |
| Evaluation set (34 questions, 5 unanswerable) | [questions.yaml](questions.yaml) |
| Retrieval quality | [retrieval.md](retrieval.md): hit@3 = 0.93 |
| Answer quality | [answers/answers.md](answers/answers.md): 67 of 102 runs pass |

## Runs

- **Search again, answer with citation:** [q29](answers/runs/q29_1.md)
- **Abstain:** [q11](answers/runs/q11_1.md),
  [returned_to_sender](traces/20261115-211107-121358_returned_to_sender.md)

## Failed question: q03

"One of my mugs arrived cracked. What should I do?" got `needs_info` in 3 of 3
runs instead of the reporting rule.

- Retrieval finds the right fragment (`damage_claims.md#reporting-damage`).
- The `complaints` skill tells the model to look up the order first and to ask
  for a photo, so it asks the customer instead of stating the rule
  ([run 1](answers/runs/q03_1.md), [run 2](answers/runs/q03_2.md)).
- Fix: for a general question without an order number, answer with the rule and
  ask for the number in the same reply.

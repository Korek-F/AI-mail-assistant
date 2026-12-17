# Checkpoints

The deliverables of every course meeting, one folder per meeting. Each folder
has a short description (`README.md`, for Meeting 5 `final_report.md`) and
copies of the traces, results and data it refers to. The originals stay in
`traces/`, `test_outputs/`, `evidence/`, `data/`, `eval/` and `knowledge/`.

| Meeting | Topic | Report | Traces and results |
| --- | --- | --- | --- |
| 1 | Agent loop | [meeting1/README.md](meeting1/README.md) | `meeting1/traces/`: successful runs from 2026-10-10 and the unsuccessful run `20261214-153301_two_orders` (step limit) |
| 2 | Tools, MCP, owner review | [meeting2/README.md](meeting2/README.md) | `meeting2/traces/`: `not_found`, `forbidden`, send, draft and reject choices, a `no_reply` failure |
| 3 | RAG and LangGraph | [meeting3/README.md](meeting3/README.md) | [retrieval.md](meeting3/retrieval.md) (retrieval report), [answers/answers.md](meeting3/answers/answers.md) (answer-quality report, separate), analysis of the failed question `q03`, `meeting3/answers/runs/` and `meeting3/traces/` (search again, abstain) |
| 4 | Visual input, safety, evaluation | [meeting4/README.md](meeting4/README.md) | `meeting4/evaluation/<campaign>/agent.md` with every run in `runs/` (photo runs `mug_*`), `meeting4/traces/` |
| 5 | Final presentation | [meeting5/final_report.md](meeting5/final_report.md) | `meeting5/evaluation/20261216-210946/agent.md`: evaluation of the final version, every run in `runs/`; `meeting5/failure/`: the citation failure; `meeting5/presentation.html` |

## Required evidence

| Requirement | Where |
| --- | --- |
| Unsuccessful Meeting 1 run | [meeting1/traces/20261214-153301_two_orders.md](meeting1/traces/20261214-153301_two_orders.md) |
| RAG run that searches again | [meeting3/answers/runs/q29_1.md](meeting3/answers/runs/q29_1.md), [meeting3/traces/20261115-210052-118209_swap_colour.md](meeting3/traces/20261115-210052-118209_swap_colour.md) |
| RAG run that abstains | [meeting3/answers/runs/q11_1.md](meeting3/answers/runs/q11_1.md), [meeting3/traces/20261115-211107-121358_returned_to_sender.md](meeting3/traces/20261115-211107-121358_returned_to_sender.md) |
| Photo runs | `meeting4/evaluation/*/runs/mug_*`, [meeting4/traces/20261129-135952_mug_crack.md](meeting4/traces/20261129-135952_mug_crack.md) |
| Answer-quality report and failed question | [meeting3/answers/answers.md](meeting3/answers/answers.md), [meeting3/README.md](meeting3/README.md#failed-question-q03) |
| Evaluation results with traces | `meeting3/answers/`, `meeting4/evaluation/`, `meeting5/evaluation/` |
| Final report (max. 2 pages) | [meeting5/final_report.md](meeting5/final_report.md) |

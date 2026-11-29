# Ideas

Not planned yet. Pick up when the current stage is done.

## Token streaming in the UI

Show the model's text token by token instead of step by step. Needs streaming
support in `llm.py` (template file, ask first), passing chunks from the worker
thread to the UI, and assembling tool-call arguments from partial chunks.
Low value while most model output is tool calls.

## Reranker for knowledge search

After dense retrieval, rerank the top candidates (for example top 10) with a
cross-encoder (FastEmbed has `TextCrossEncoder`) and keep the best 3. Add it
only if the retrieval report shows the right fragment found but ranked too low.
Compare hit@3 and MRR with and without it on the dev set.

## Hybrid search with BM25

Combine dense search with keyword search (BM25, for example `rank-bm25` or
FastEmbed's sparse `Qdrant/bm25`) and merge the two lists with reciprocal rank
fusion. Dense search alone missed exact words in the first retrieval report:
q29 ("Can I call you") did not find "We do not offer phone support" and q34
("Can I swap my mug") did not find "We do not swap items directly". Measure
hit@3 and MRR before and after.

## LLM-as-judge for reply quality

The agent evaluation checks only deterministic facts: outcome, required
citations and forbidden strings. A judge model could also score whether the
reply answers every question, matches the reply style skill and states only
facts from the order data and cited fragments. Add it after the deterministic
evaluation is stable. Use a fixed rubric, keep the judge model and prompt in
the report, and check it against a few hand-labelled replies first.

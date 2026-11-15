# Ideas

Not planned yet. Pick up when the current stage is done.

## Owner edits the reply text directly

In the review pause, the owner can edit the proposed reply in the UI and send it
without another model call: resume with `send(text=...)`. The `review` node sends
the edited text instead of the proposal. Trace records both versions.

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

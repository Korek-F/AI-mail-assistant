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

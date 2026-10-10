# Rules

- Everything in English: code, names, docs, prompts, commit messages.
- No comments or docstrings in code.
- Write only the code the user asks for. Nothing extra, no speculative features.
- Choose the simplest approach that is still safe and correct.
- Follow `ROADMAP.md`. Work only on the current stage and add files or folders
  only when the task needs them.
- No LangChain, LangGraph or other agent frameworks before Stage 3.
- Do not change the template files (`llm.py`, `tracing.py`, `tests/test_setup.py`)
  unless the user asks.
- The model decides; Python code validates every tool call and enforces limits.
- Course limits: model `google/gemma-4-26b-a4b-it`, at most 12 model steps per
  run.
- Never read, print or commit `.env` or the API key. Never put secrets in traces.
- Tests use `MockClient` only, never live API calls.
- Use only fictional data. No real emails or personal data.
- After changes run `uv run pytest` and `uv run ruff check .`.
- End every response with a short suggested commit message.

from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from agent_project.knowledge.search import search_knowledge
from agent_project.paths import EVAL_QUESTIONS_PATH, ROOT, TEST_OUTPUTS_DIR

TOP_K = 3


def load_questions(questions_path: Path = EVAL_QUESTIONS_PATH) -> list[dict[str, Any]]:
    return yaml.safe_load(questions_path.read_text(encoding="utf-8"))


def evaluate_question(
    question: dict[str, Any], search: Callable[..., list[dict]]
) -> dict[str, Any]:
    hits = search(query=question["question"], limit=TOP_K)
    expected = set(question["expected_sources"])
    rank = next((i for i, hit in enumerate(hits, 1) if hit["source"] in expected), None)
    if not expected:
        result = "n/a"
    elif rank:
        result = f"hit ({rank})"
    else:
        result = "miss"
    return {**question, "hits": hits, "result": result}


def format_report(results: list[dict[str, Any]]) -> str:
    scored = [r for r in results if r["result"] != "n/a"]
    hits = [r for r in scored if r["result"].startswith("hit")]
    lines = [
        "# Retrieval evaluation",
        "",
        f"hit@{TOP_K}: {len(hits)}/{len(scored)} = {len(hits) / len(scored):.2f}"
        " (questions without an answer are not scored)",
        "",
        "| ID | Decision | Question | Expected | Top results | Result |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in results:
        top = "<br>".join(f"{h['score']:.3f} `{h['source']}`" for h in r["hits"])
        expected = "<br>".join(f"`{s}`" for s in r["expected_sources"]) or "-"
        lines.append(
            f"| {r['id']} | {r['expected_decision']} | {r['question']} | "
            f"{expected} | {top} | {r['result']} |"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    results = [
        evaluate_question(question=question, search=search_knowledge)
        for question in load_questions()
    ]
    report_dir = TEST_OUTPUTS_DIR / datetime.now().strftime("%Y%m%d-%H%M%S")
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / "retrieval.md"
    report_path.write_text(format_report(results=results), encoding="utf-8")
    print(f"Report: {report_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

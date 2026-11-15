from pathlib import Path

import numpy as np
import yaml

from agent_project.knowledge import indexing
from agent_project.knowledge.indexing import (
    Fragment,
    fingerprint,
    heading_slug,
    load_fragments,
    split_document,
)
from agent_project.knowledge.search import rank, search_knowledge

ROOT = Path(__file__).resolve().parents[1]
WORDS = ["dishwasher", "switzerland", "refund", "cracked", "gold", "deposit"]


class WordCountModel:
    def vector(self, text: str) -> np.ndarray:
        lowered = text.lower()
        return np.array([lowered.count(word) for word in WORDS] + [1.0])

    def passage_embed(self, texts):
        return [self.vector(text) for text in texts]

    def query_embed(self, texts):
        return [self.vector(text) for text in texts]


def test_heading_slug() -> None:
    assert heading_slug("United Kingdom and Switzerland") == (
        "united-kingdom-and-switzerland"
    )


def test_split_document_keeps_source_and_title(tmp_path) -> None:
    path = tmp_path / "shipping.md"
    path.write_text(
        "# Shipping\n\nIntro without heading.\n\n## European Union\n\nFast.\n\n"
        "## Empty\n\n## UK & Switzerland\n\nSlow.\n",
        encoding="utf-8",
    )
    assert split_document(path=path) == [
        Fragment("shipping.md#european-union", "Shipping: European Union\nFast."),
        Fragment("shipping.md#uk-switzerland", "Shipping: UK & Switzerland\nSlow."),
    ]


def test_every_expected_source_is_a_fragment() -> None:
    sources = {fragment.source for fragment in load_fragments()}
    questions = yaml.safe_load((ROOT / "eval" / "questions.yaml").read_text())
    expected = {s for question in questions for s in question["expected_sources"]}
    assert expected <= sources
    assert len(sources) == len(load_fragments())


def test_fingerprint_changes_with_content() -> None:
    first = [Fragment("a.md#x", "one")]
    assert fingerprint(first) == fingerprint(list(first))
    assert fingerprint(first) != fingerprint([Fragment("a.md#x", "two")])


def test_rank_orders_by_cosine_similarity() -> None:
    vectors = np.array([[1.0, 0.0], [0.6, 0.8], [0.0, 1.0]])
    result = rank(query_vector=np.array([0.0, 2.0]), vectors=vectors, limit=2)
    assert [i for i, _ in result] == [2, 1]
    assert round(result[0][1], 3) == 1.0


def test_search_builds_index_and_returns_sources(tmp_path, monkeypatch) -> None:
    fragments = [
        Fragment("care.md#dishwasher", "Care: Dishwasher\nMugs are dishwasher safe."),
        Fragment(
            "shipping.md#switzerland", "Shipping: Switzerland\nSwitzerland 5 days."
        ),
        Fragment("returns.md#refunds", "Returns: Refunds\nRefund in 5 days."),
    ]
    monkeypatch.setattr(indexing, "embedding_model", WordCountModel)
    monkeypatch.setattr(indexing, "load_fragments", lambda: fragments)
    index_path = tmp_path / "index.npz"

    hits = search_knowledge(
        query="Do you ship to Switzerland?", limit=2, index_path=index_path
    )

    assert index_path.exists()
    assert hits[0]["source"] == "shipping.md#switzerland"
    assert set(hits[0]) == {"source", "text", "score"}
    assert len(hits) == 2

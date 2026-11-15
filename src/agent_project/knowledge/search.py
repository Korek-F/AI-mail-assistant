import argparse
from pathlib import Path

import numpy as np

from agent_project.knowledge import indexing
from agent_project.paths import INDEX_PATH


def load_index(index_path: Path = INDEX_PATH):
    if not index_path.exists():
        indexing.build_index(index_path=index_path)
    index = np.load(index_path)
    if str(index["fingerprint"]) != indexing.fingerprint(indexing.load_fragments()):
        indexing.build_index(index_path=index_path)
        index = np.load(index_path)
    return index


def rank(
    query_vector: np.ndarray, vectors: np.ndarray, limit: int
) -> list[tuple[int, float]]:
    scores = vectors @ indexing.normalize(query_vector)
    order = np.argsort(-scores, kind="stable")[:limit]
    return [(int(i), float(scores[i])) for i in order]


def search_knowledge(
    query: str, limit: int = 3, index_path: Path = INDEX_PATH
) -> list[dict]:
    index = load_index(index_path=index_path)
    query_vector = next(iter(indexing.embedding_model().query_embed([query])))
    return [
        {
            "source": str(index["sources"][i]),
            "text": str(index["texts"][i]),
            "score": round(score, 4),
        }
        for i, score in rank(
            query_vector=np.array(query_vector), vectors=index["vectors"], limit=limit
        )
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="Search the shop knowledge index.")
    parser.add_argument("query")
    parser.add_argument("--limit", type=int, default=3)
    args = parser.parse_args()
    for hit in search_knowledge(query=args.query, limit=args.limit):
        print(f"{hit['score']:.3f}  {hit['source']}")
        print(f"       {hit['text'].splitlines()[0]}")


if __name__ == "__main__":
    main()

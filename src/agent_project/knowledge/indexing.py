import hashlib
import json
import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import numpy as np

from agent_project.paths import EMBEDDING_CACHE_DIR, INDEX_PATH, KNOWLEDGE_DIR

EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"


@dataclass(frozen=True)
class Fragment:
    source: str
    text: str


def heading_slug(heading: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", heading.lower()).strip("-")


# TODO improve chunking
def split_document(path: Path) -> list[Fragment]:
    fragments = []
    title = path.stem
    heading = None
    lines: list[str] = []

    def close_section() -> None:
        body = "\n".join(lines).strip()
        if heading and body:
            fragments.append(
                Fragment(
                    source=f"{path.name}#{heading_slug(heading)}",
                    text=f"{title}: {heading}\n{body}",
                )
            )

    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            title = line[2:].strip()
        elif line.startswith("## "):
            close_section()
            heading = line[3:].strip()
            lines = []
        else:
            lines.append(line)
    close_section()
    return fragments


def load_fragments(knowledge_dir: Path = KNOWLEDGE_DIR) -> list[Fragment]:
    return [
        fragment
        for path in sorted(knowledge_dir.glob("*.md"))
        for fragment in split_document(path=path)
    ]


def fingerprint(fragments: list[Fragment]) -> str:
    content = json.dumps(
        [EMBEDDING_MODEL, [[f.source, f.text] for f in fragments]], ensure_ascii=False
    )
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


@cache
def embedding_model():
    from fastembed import TextEmbedding

    return TextEmbedding(model_name=EMBEDDING_MODEL, cache_dir=str(EMBEDDING_CACHE_DIR))


def normalize(vectors: np.ndarray) -> np.ndarray:
    return vectors / np.linalg.norm(vectors, axis=-1, keepdims=True)


def build_index(index_path: Path = INDEX_PATH) -> int:
    fragments = load_fragments()
    vectors = np.array(
        list(embedding_model().passage_embed([f.text for f in fragments]))
    )
    index_path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(
        index_path,
        vectors=normalize(vectors),
        sources=np.array([f.source for f in fragments]),
        texts=np.array([f.text for f in fragments]),
        fingerprint=np.array(fingerprint(fragments)),
    )
    return len(fragments)


def main() -> None:
    count = build_index()
    print(f"Indexed {count} fragments into {INDEX_PATH}")


if __name__ == "__main__":
    main()

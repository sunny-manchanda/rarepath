"""Turn the six official-guidance Markdown files into a local search index.

Run this file whenever the source guidance changes.  It performs three jobs:

1. separates each file's YAML identity card from its Markdown body;
2. divides the body into overlapping, heading-aware excerpts called chunks;
3. converts each chunk into a local numeric embedding and saves everything.

No guidance text is sent to a hosted embedding API.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from fastembed import TextEmbedding


REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
GUIDANCE_DIR = REPOSITORY_ROOT / "data" / "official_guidance"
INDEX_DIR = REPOSITORY_ROOT / "rag" / "index"
MODEL_CACHE_DIR = REPOSITORY_ROOT / "rag" / "model_cache"
CHUNKS_PATH = INDEX_DIR / "guidance_chunks.json"
EMBEDDINGS_PATH = INDEX_DIR / "guidance_embeddings.npy"
MANIFEST_PATH = INDEX_DIR / "manifest.json"

MODEL_NAME = "BAAI/bge-small-en-v1.5"
TARGET_TOKENS = 400
OVERLAP_TOKENS = 60
REQUIRED_METADATA = (
    "source",
    "title",
    "url",
    "authority",
    "jurisdiction",
    "retrieved_date",
)

FRONT_MATTER_RE = re.compile(
    r"\A---\s*\r?\n(?P<yaml>.*?)\r?\n---\s*(?:\r?\n|\Z)",
    re.DOTALL,
)
HEADING_RE = re.compile(r"^(?P<marks>#{1,6})\s+(?P<title>.+?)\s*$", re.MULTILINE)

# This intentionally approximates tokens.  It counts words, numbers, and
# punctuation separately, which is close enough for "roughly 400 tokens."
TOKEN_RE = re.compile(r"\w+|[^\w\s]", re.UNICODE)


def parse_guidance_file(path: Path) -> tuple[dict[str, str], str, int]:
    """Return validated YAML metadata, Markdown body, and body's file offset."""

    raw_text = path.read_text(encoding="utf-8")
    match = FRONT_MATTER_RE.match(raw_text)
    if match is None:
        raise ValueError(f"{path.name} has no valid YAML front-matter")

    loaded = yaml.safe_load(match.group("yaml"))
    if not isinstance(loaded, dict):
        raise ValueError(f"{path.name} front-matter must be a YAML object")

    missing = [field for field in REQUIRED_METADATA if not loaded.get(field)]
    if missing:
        raise ValueError(
            f"{path.name} is missing metadata: {', '.join(missing)}"
        )

    # Convert dates and other YAML scalar types to stable strings before JSON.
    metadata = {field: str(loaded[field]) for field in REQUIRED_METADATA}
    return metadata, raw_text[match.end() :], match.end()


def _sections(body: str) -> list[tuple[str, int, int]]:
    """Split a body at headings and remember the active heading hierarchy."""

    headings = list(HEADING_RE.finditer(body))
    sections: list[tuple[str, int, int]] = []
    heading_stack: list[str] = []

    if headings and body[: headings[0].start()].strip():
        sections.append(("Document preface", 0, headings[0].start()))

    for index, heading in enumerate(headings):
        level = len(heading.group("marks"))
        heading_stack = heading_stack[: level - 1]
        heading_stack.append(heading.group("title").strip())
        content_start = heading.end()
        content_end = (
            headings[index + 1].start()
            if index + 1 < len(headings)
            else len(body)
        )
        if body[content_start:content_end].strip():
            sections.append(
                (" > ".join(heading_stack), content_start, content_end)
            )

    if not headings and body.strip():
        sections.append(("Document", 0, len(body)))
    return sections


def _choose_window_end(
    text: str,
    tokens: list[re.Match[str]],
    start_token: int,
) -> int:
    """Prefer ending a 400-token window at the preceding paragraph boundary."""

    hard_end = min(start_token + TARGET_TOKENS, len(tokens))
    if hard_end == len(tokens):
        return hard_end

    # Do not make an unusually small chunk just to reach a paragraph break.
    minimum_end = min(start_token + 280, hard_end)
    minimum_char = tokens[minimum_end - 1].end()
    maximum_char = tokens[hard_end - 1].end()
    paragraph_ends = [
        boundary.end()
        for boundary in re.finditer(r"\r?\n\s*\r?\n", text)
        if minimum_char <= boundary.end() <= maximum_char
    ]
    if not paragraph_ends:
        return hard_end

    chosen_char = paragraph_ends[-1]
    for token_index in range(hard_end - 1, minimum_end - 2, -1):
        if tokens[token_index].end() <= chosen_char:
            return token_index + 1
    return hard_end


def chunk_document(
    path: Path,
    metadata: dict[str, str],
    body: str,
    body_offset: int,
) -> list[dict[str, Any]]:
    """Create heading-contained windows with about 400 tokens and 60 overlap."""

    raw_text = path.read_text(encoding="utf-8")
    chunks: list[dict[str, Any]] = []

    for heading, section_start, section_end in _sections(body):
        section_text = body[section_start:section_end]
        tokens = list(TOKEN_RE.finditer(section_text))
        start_token = 0

        while start_token < len(tokens):
            end_token = _choose_window_end(section_text, tokens, start_token)
            local_start = tokens[start_token].start()
            local_end = tokens[end_token - 1].end()
            text = section_text[local_start:local_end]
            absolute_start = body_offset + section_start + local_start
            absolute_end = body_offset + section_start + local_end
            chunk_metadata: dict[str, Any] = {
                **metadata,
                "source_file": path.name,
                "heading": heading,
                "start_char": absolute_start,
                "end_char": absolute_end,
                "start_line": raw_text.count("\n", 0, absolute_start) + 1,
                "end_line": raw_text.count("\n", 0, absolute_end) + 1,
            }
            chunks.append(
                {
                    "text": text,
                    # Title and heading help retrieval, while `text` remains an
                    # exact source excerpt for later quotations.
                    "search_text": (
                        f"{metadata['title']}\n{heading}\n{text}"
                    ),
                    "metadata": chunk_metadata,
                }
            )
            if end_token == len(tokens):
                break
            start_token = max(start_token + 1, end_token - OVERLAP_TOKENS)

    total = len(chunks)
    for index, chunk in enumerate(chunks):
        chunk["chunk_id"] = f"{path.stem}::{index:04d}"
        chunk["metadata"]["chunk_index"] = index
        chunk["metadata"]["chunk_count"] = total
    return chunks


def _normalize_rows(vectors: np.ndarray) -> np.ndarray:
    """Make each vector length one so a dot product is cosine similarity."""

    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    norms[norms == 0] = 1
    return vectors / norms


def _atomic_json(path: Path, payload: Any) -> None:
    """Replace a JSON file only after its complete new version is written."""

    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def ingest() -> tuple[list[dict[str, Any]], dict[str, int], dict[str, int]]:
    """Build and save the index, returning counts for the printed report."""

    paths = sorted(GUIDANCE_DIR.glob("*.md"))
    if len(paths) != 6:
        raise ValueError(
            f"Expected six guidance files in {GUIDANCE_DIR}, found {len(paths)}"
        )

    all_chunks: list[dict[str, Any]] = []
    file_counts: dict[str, int] = {}
    jurisdiction_counts: Counter[str] = Counter()
    for path in paths:
        metadata, body, body_offset = parse_guidance_file(path)
        chunks = chunk_document(path, metadata, body, body_offset)
        all_chunks.extend(chunks)
        file_counts[path.name] = len(chunks)
        jurisdiction_counts[metadata["jurisdiction"]] += len(chunks)

    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    MODEL_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    model = TextEmbedding(
        model_name=MODEL_NAME,
        cache_dir=str(MODEL_CACHE_DIR),
    )
    vectors = np.asarray(
        list(
            model.passage_embed(
                (chunk["search_text"] for chunk in all_chunks),
                batch_size=32,
            )
        ),
        dtype=np.float32,
    )
    vectors = _normalize_rows(vectors)

    chunks_to_save = [
        {
            "chunk_id": chunk["chunk_id"],
            "text": chunk["text"],
            "search_text": chunk["search_text"],
            "metadata": chunk["metadata"],
        }
        for chunk in all_chunks
    ]
    _atomic_json(CHUNKS_PATH, chunks_to_save)
    temporary_vectors = EMBEDDINGS_PATH.with_suffix(".npy.tmp")
    with temporary_vectors.open("wb") as vector_file:
        np.save(vector_file, vectors)
    temporary_vectors.replace(EMBEDDINGS_PATH)
    _atomic_json(
        MANIFEST_PATH,
        {
            "model_name": MODEL_NAME,
            "chunk_target_tokens": TARGET_TOKENS,
            "chunk_overlap_tokens": OVERLAP_TOKENS,
            "chunk_count": len(all_chunks),
            "embedding_dimensions": int(vectors.shape[1]),
        },
    )
    return all_chunks, file_counts, dict(jurisdiction_counts)


def main() -> None:
    """Build the index and print the requested human-readable counts."""

    chunks, file_counts, jurisdiction_counts = ingest()
    print("Chunk counts per file")
    print("---------------------")
    for file_name, count in file_counts.items():
        print(f"{file_name:<58} {count:>4}")

    print("\nChunk counts per jurisdiction")
    print("-----------------------------")
    for jurisdiction, count in sorted(jurisdiction_counts.items()):
        print(f"{jurisdiction:<20} {count:>4}")
    print(f"{'TOTAL':<20} {len(chunks):>4}")
    print(f"\nIndex saved in: {INDEX_DIR}")


if __name__ == "__main__":
    main()


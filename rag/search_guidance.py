"""Search the local official-guidance index in three complementary ways."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
from fastembed import TextEmbedding
from rank_bm25 import BM25Okapi

from rag.ingest_guidance import (
    CHUNKS_PATH,
    EMBEDDINGS_PATH,
    MANIFEST_PATH,
    MODEL_CACHE_DIR,
)


TOKEN_RE = re.compile(r"[a-z0-9]+(?:[._/-][a-z0-9]+)*", re.IGNORECASE)
RRF_CONSTANT = 60


@dataclass(frozen=True)
class SearchResult:
    """One returned excerpt, including where it came from and why it ranked."""

    chunk_id: str
    text: str
    metadata: dict[str, Any]
    score: float
    rank: int
    method: Literal["dense", "sparse", "hybrid"]


_chunks: list[dict[str, Any]] | None = None
_embeddings: np.ndarray | None = None
_manifest: dict[str, Any] | None = None
_model: TextEmbedding | None = None


def _load_index() -> tuple[list[dict[str, Any]], np.ndarray, dict[str, Any]]:
    """Read saved chunks/vectors once, then reuse them for later searches."""

    global _chunks, _embeddings, _manifest
    if _chunks is None or _embeddings is None or _manifest is None:
        missing = [
            str(path)
            for path in (CHUNKS_PATH, EMBEDDINGS_PATH, MANIFEST_PATH)
            if not path.exists()
        ]
        if missing:
            raise FileNotFoundError(
                "Guidance index is missing. Run "
                "`python rag/ingest_guidance.py` first. Missing: "
                + ", ".join(missing)
            )
        _chunks = json.loads(CHUNKS_PATH.read_text(encoding="utf-8"))
        _embeddings = np.load(EMBEDDINGS_PATH)
        _manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        if len(_chunks) != len(_embeddings):
            raise ValueError("Chunk and embedding counts do not match")
    return _chunks, _embeddings, _manifest


def _embedding_model(model_name: str) -> TextEmbedding:
    """Load the local ONNX model only when dense search is first requested."""

    global _model
    if _model is None:
        _model = TextEmbedding(
            model_name=model_name,
            cache_dir=str(MODEL_CACHE_DIR),
        )
    return _model


def _jurisdiction_rows(
    chunks: list[dict[str, Any]], jurisdiction: str
) -> list[int]:
    """Filter first: return only row numbers belonging to the jurisdiction."""

    wanted = jurisdiction.strip().casefold()
    rows = [
        index
        for index, chunk in enumerate(chunks)
        if str(chunk["metadata"]["jurisdiction"]).strip().casefold() == wanted
    ]
    if not rows:
        raise ValueError(f"No indexed guidance for jurisdiction {jurisdiction!r}")
    return rows


def _tokens(text: str) -> list[str]:
    """Apply the same simple, case-insensitive tokenization to query and text."""

    return TOKEN_RE.findall(text.casefold())


def dense_search(query: str, jurisdiction: str, k: int = 5) -> list[SearchResult]:
    """Rank jurisdiction-filtered excerpts by local embedding similarity."""

    if k < 1:
        return []
    chunks, embeddings, manifest = _load_index()
    rows = _jurisdiction_rows(chunks, jurisdiction)

    # Crucially, `candidate_vectors` contains only this jurisdiction before any
    # score is computed or ranked.
    candidate_vectors = embeddings[rows]
    model = _embedding_model(manifest["model_name"])
    query_vector = np.asarray(next(iter(model.query_embed(query))), dtype=np.float32)
    query_norm = np.linalg.norm(query_vector)
    if query_norm:
        query_vector = query_vector / query_norm
    scores = candidate_vectors @ query_vector
    order = np.argsort(-scores)[: min(k, len(rows))]
    return [
        SearchResult(
            chunk_id=chunks[rows[local_index]]["chunk_id"],
            text=chunks[rows[local_index]]["text"],
            metadata=chunks[rows[local_index]]["metadata"],
            score=float(scores[local_index]),
            rank=rank,
            method="dense",
        )
        for rank, local_index in enumerate(order, start=1)
    ]


def sparse_search(query: str, jurisdiction: str, k: int = 5) -> list[SearchResult]:
    """Rank jurisdiction-filtered excerpts with BM25 keyword matching."""

    if k < 1:
        return []
    chunks, _embeddings_unused, _manifest_unused = _load_index()
    rows = _jurisdiction_rows(chunks, jurisdiction)

    # The BM25 corpus is constructed only from already-filtered chunks.  A
    # document from another country therefore cannot influence IDF or ranking.
    candidate_chunks = [chunks[row] for row in rows]
    corpus = [_tokens(chunk["search_text"]) for chunk in candidate_chunks]
    bm25 = BM25Okapi(corpus)
    scores = np.asarray(bm25.get_scores(_tokens(query)), dtype=np.float64)
    order = np.argsort(-scores, kind="stable")[: min(k, len(rows))]
    return [
        SearchResult(
            chunk_id=candidate_chunks[local_index]["chunk_id"],
            text=candidate_chunks[local_index]["text"],
            metadata=candidate_chunks[local_index]["metadata"],
            score=float(scores[local_index]),
            rank=rank,
            method="sparse",
        )
        for rank, local_index in enumerate(order, start=1)
    ]


def hybrid_search(query: str, jurisdiction: str, k: int = 5) -> list[SearchResult]:
    """Merge dense and BM25 ranks with reciprocal-rank fusion (RRF)."""

    if k < 1:
        return []
    chunks, _embeddings_unused, _manifest_unused = _load_index()
    jurisdiction_size = len(_jurisdiction_rows(chunks, jurisdiction))
    pool_size = min(jurisdiction_size, max(20, k * 4))
    dense = dense_search(query, jurisdiction, pool_size)
    sparse = sparse_search(query, jurisdiction, pool_size)

    # RRF gives 1/(constant + rank) points from each list.  It uses rank rather
    # than raw scores because cosine similarity and BM25 use different scales.
    fused_scores: dict[str, float] = {}
    by_id: dict[str, SearchResult] = {}
    for result_list in (dense, sparse):
        for result in result_list:
            by_id[result.chunk_id] = result
            fused_scores[result.chunk_id] = fused_scores.get(result.chunk_id, 0) + (
                1 / (RRF_CONSTANT + result.rank)
            )

    ordered_ids = sorted(
        fused_scores,
        key=lambda chunk_id: (-fused_scores[chunk_id], chunk_id),
    )[:k]
    return [
        SearchResult(
            chunk_id=chunk_id,
            text=by_id[chunk_id].text,
            metadata=by_id[chunk_id].metadata,
            score=fused_scores[chunk_id],
            rank=rank,
            method="hybrid",
        )
        for rank, chunk_id in enumerate(ordered_ids, start=1)
    ]


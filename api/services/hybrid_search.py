"""Hybrid search service: Reciprocal Rank Fusion of BM25 (FTS5) and semantic results.

RRF formula
───────────
score(doc) = Σ 1 / (k + rank_i)   where k=60 (standard constant)

Each retriever contributes its own ranked list.  Documents appearing in both
lists receive additive scores, so they naturally rise above documents found
by only one method.  k=60 dampens the penalty for being ranked lower — a
document at rank 10 is not much worse than one at rank 1.

Both retrievers are over-fetched (up to 3× k, capped at 50) before fusion so
the best match in the filtered set is not lost to the per-retriever cap.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from services.embeddings import (  # pyright: ignore[reportImplicitRelativeImport]
    search_chapters,
    search_characters,
    search_lore_documents,
)
from services.fts_search import (  # pyright: ignore[reportImplicitRelativeImport]
    search_chapters_fts,
    search_characters_fts,
    search_lore_fts,
)

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

_RRF_K = 60


def _rrf_score(rank: int) -> float:
    return 1.0 / (_RRF_K + rank)


def _fuse(fts_ids: list[int], sem_ids: list[int], k: int) -> list[tuple[int, float]]:
    scores: dict[int, float] = {}
    for rank, entity_id in enumerate(fts_ids, start=1):
        scores[entity_id] = scores.get(entity_id, 0.0) + _rrf_score(rank)
    for rank, entity_id in enumerate(sem_ids, start=1):
        scores[entity_id] = scores.get(entity_id, 0.0) + _rrf_score(rank)
    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    return ranked[:k]


async def hybrid_search_chapters(
    query: str,
    db: "Session",
    k: int = 10,
    book_id: int | None = None,
    project_id: int | None = None,
) -> list[dict[str, object]]:
    over_k = min(k * 3, 50)

    fts_results = search_chapters_fts(query, db, k=over_k, book_id=book_id, project_id=project_id)
    sem_results = await search_chapters(query, db, k=over_k, book_id=book_id, project_id=project_id)

    fts_by_id = {cast(int, r["chapter_id"]): r for r in fts_results}
    sem_by_id = {cast(int, r["chapter_id"]): r for r in sem_results}

    fused = _fuse(list(fts_by_id), list(sem_by_id), k)

    results: list[dict[str, object]] = []
    for chapter_id, rrf_score in fused:
        entry: dict[str, object] = {"chapter_id": chapter_id, "rrf_score": round(rrf_score, 6)}
        fts = fts_by_id.get(chapter_id)
        sem = sem_by_id.get(chapter_id)
        if fts:
            entry["title"] = fts["title"]
            entry["book_id"] = fts["book_id"]
            entry["project_id"] = fts["project_id"]
            entry["fts_rank"] = fts["rank"]
            entry["snippet"] = fts["snippet"]
        if sem:
            entry.setdefault("title", sem["title"])
            entry.setdefault("book_id", sem["book_id"])
            entry["distance"] = sem["distance"]
            entry["content_preview"] = sem["content_preview"]
            if sem.get("sequence") is not None:
                entry["sequence"] = sem["sequence"]
        results.append(entry)

    return results


async def hybrid_search_lore(
    query: str,
    db: "Session",
    k: int = 10,
    project_id: int | None = None,
    folder_id: int | None = None,
) -> list[dict[str, object]]:
    over_k = min(k * 3, 50)

    fts_results = search_lore_fts(query, db, k=over_k, project_id=project_id, folder_id=folder_id)
    sem_results = await search_lore_documents(query, db, k=over_k, project_id=project_id)

    fts_by_id = {cast(int, r["document_id"]): r for r in fts_results}
    sem_by_id = {cast(int, r["document_id"]): r for r in sem_results}

    fused = _fuse(list(fts_by_id), list(sem_by_id), k)

    results: list[dict[str, object]] = []
    for document_id, rrf_score in fused:
        entry: dict[str, object] = {
            "document_id": document_id,
            "rrf_score": round(rrf_score, 6),
        }
        fts = fts_by_id.get(document_id)
        sem = sem_by_id.get(document_id)
        if fts:
            entry["title"] = fts["title"]
            entry["project_id"] = fts["project_id"]
            entry["folder_id"] = fts["folder_id"]
            entry["fts_rank"] = fts["rank"]
            entry["snippet"] = fts["snippet"]
        if sem:
            entry.setdefault("title", sem["title"])
            entry.setdefault("project_id", sem["project_id"])
            entry.setdefault("folder_id", sem["folder_id"])
            entry["distance"] = sem["distance"]
            entry["content_preview"] = sem["content_preview"]
        results.append(entry)

    return results


async def hybrid_search_characters(
    query: str,
    db: "Session",
    k: int = 10,
    project_id: int | None = None,
) -> list[dict[str, object]]:
    over_k = min(k * 3, 50)

    fts_results = search_characters_fts(query, db, k=over_k, project_id=project_id)
    sem_results = await search_characters(query, db, k=over_k, project_id=project_id)

    fts_by_id = {cast(int, r["character_id"]): r for r in fts_results}
    sem_by_id = {cast(int, r["character_id"]): r for r in sem_results}

    fused = _fuse(list(fts_by_id), list(sem_by_id), k)

    results: list[dict[str, object]] = []
    for character_id, rrf_score in fused:
        entry: dict[str, object] = {
            "character_id": character_id,
            "rrf_score": round(rrf_score, 6),
        }
        fts = fts_by_id.get(character_id)
        sem = sem_by_id.get(character_id)
        if fts:
            entry["name"] = fts["name"]
            entry["project_id"] = fts["project_id"]
            entry["aliases"] = fts["aliases"]
            entry["fts_rank"] = fts["rank"]
            entry["snippet"] = fts["snippet"]
        if sem:
            entry.setdefault("name", sem["name"])
            entry.setdefault("project_id", sem["project_id"])
            entry.setdefault("aliases", sem["aliases"])
            entry["distance"] = sem["distance"]
            entry["description_preview"] = sem["description_preview"]
        results.append(entry)

    return results

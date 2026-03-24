"""
Scaling engine for long-form verification workloads.
"""

from __future__ import annotations

import asyncio
import math
import re
from typing import Awaitable, Callable


ClaimExtractor = Callable[[str], Awaitable[list[dict]]]
ProgressCallback = Callable[[dict], None] | None


def chunk_text(text: str, chunk_size: int = 3000, overlap: int = 300) -> list[str]:
    if not text:
        return []

    if len(text) <= chunk_size:
        return [text]

    chunks: list[str] = []
    start = 0
    text_length = len(text)

    while start < text_length:
        end = min(start + chunk_size, text_length)
        window = text[start:end]

        if end < text_length:
            sentence_end = max(window.rfind(". "), window.rfind("? "), window.rfind("! "), window.rfind("\n"))
            if sentence_end > chunk_size // 2:
                end = start + sentence_end + 1
                window = text[start:end]

        chunks.append(window.strip())
        if end >= text_length:
            break
        start = max(end - overlap, start + 1)

    return [chunk for chunk in chunks if chunk]


def _claim_priority(claim: dict) -> float:
    text = claim.get("text", "")
    if not text:
        return 0.0

    score = min(len(text) / 120, 3.0)
    if re.search(r"\b\d+(?:\.\d+)?%?\b", text):
        score += 2.0
    if claim.get("category") in {"statistical", "temporal", "comparative"}:
        score += 1.5
    if claim.get("is_temporal"):
        score += 1.0
    if re.search(r"\b(will|today|tomorrow|current|latest|breaking|urgent)\b", text, re.IGNORECASE):
        score += 1.25
    return round(score, 3)


async def extract_claims_parallel(
    text: str,
    extractor: ClaimExtractor,
    chunk_size: int = 3000,
    max_workers: int = 4,
    on_progress: ProgressCallback = None,
) -> list[list[dict]]:
    chunks = chunk_text(text, chunk_size=chunk_size)
    if not chunks:
        return []

    semaphore = asyncio.Semaphore(max_workers)
    total = len(chunks)

    async def run_single(index: int, chunk: str) -> list[dict]:
        async with semaphore:
            claims = await extractor(chunk)
            enriched: list[dict] = []
            for claim in claims or []:
                item = dict(claim)
                item["source_chunk"] = index
                item["importance"] = _claim_priority(item)
                enriched.append(item)
            if on_progress:
                on_progress(
                    {
                        "stage": "scaling.extract",
                        "chunk_index": index + 1,
                        "chunk_count": total,
                        "claim_count": len(enriched),
                    }
                )
            return enriched

    return await asyncio.gather(*[run_single(index, chunk) for index, chunk in enumerate(chunks)])


def merge_claims(claim_batches: list[list[dict]], claim_limit: int = 24) -> list[dict]:
    seen: dict[str, dict] = {}

    for batch in claim_batches:
        for claim in batch:
            text = re.sub(r"\s+", " ", claim.get("text", "").strip())
            if not text:
                continue

            key = re.sub(r"[^a-z0-9]+", "", text.lower())
            existing = seen.get(key)
            if existing is None or claim.get("importance", 0) > existing.get("importance", 0):
                merged = dict(claim)
                merged["text"] = text
                seen[key] = merged

    ranked = sorted(
        seen.values(),
        key=lambda claim: (claim.get("importance", 0), len(claim.get("text", ""))),
        reverse=True,
    )[:claim_limit]

    merged_claims: list[dict] = []
    for index, claim in enumerate(ranked, start=1):
        item = dict(claim)
        item["id"] = index
        item["depends_on"] = [dep for dep in claim.get("depends_on", []) if isinstance(dep, int) and dep < index]
        merged_claims.append(item)
    return merged_claims


async def process_batches(
    text: str,
    extractor: ClaimExtractor,
    chunk_size: int = 3000,
    batch_size: int = 4,
    claim_limit: int = 24,
    on_progress: ProgressCallback = None,
) -> dict:
    chunks = chunk_text(text, chunk_size=chunk_size)
    if not chunks:
        return {
            "claims": [],
            "chunk_count": 0,
            "batch_count": 0,
            "estimated_tokens": 0,
        }

    batches = math.ceil(len(chunks) / max(batch_size, 1))
    all_claims: list[list[dict]] = []

    for batch_index in range(batches):
        slice_start = batch_index * batch_size
        slice_end = slice_start + batch_size
        batch_chunks = chunks[slice_start:slice_end]
        batch_text = "\n\n".join(batch_chunks)

        batch_claims = await extract_claims_parallel(
            batch_text,
            extractor=extractor,
            chunk_size=chunk_size,
            max_workers=min(batch_size, 4),
            on_progress=on_progress,
        )
        all_claims.extend(batch_claims)

        if on_progress:
            on_progress(
                {
                    "stage": "scaling.batch",
                    "batch_index": batch_index + 1,
                    "batch_count": batches,
                    "chunk_count": len(chunks),
                }
            )

    return {
        "claims": merge_claims(all_claims, claim_limit=claim_limit),
        "chunk_count": len(chunks),
        "batch_count": batches,
        "estimated_tokens": math.ceil(len(text) / 4),
    }

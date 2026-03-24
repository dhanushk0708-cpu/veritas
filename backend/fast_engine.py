"""
Fast verification orchestration helpers.
"""

from __future__ import annotations

import asyncio
import time
from typing import Awaitable, Callable

from scaling_engine import process_batches


MAX_CLAIMS = 8
TARGET_RESPONSE_SECONDS = 45

ClaimExtractor = Callable[[str], Awaitable[list[dict]]]
Searcher = Callable[[dict], Awaitable[list[dict]]]
Verifier = Callable[[dict, list[dict]], Awaitable[dict]]
ProgressCallback = Callable[[dict], None] | None


def _priority_score(claim: dict) -> float:
    text = claim.get("text", "")
    score = len(text) / 80
    if any(char.isdigit() for char in text):
        score += 1.75
    if claim.get("is_temporal"):
        score += 1.0
    if claim.get("category") in {"statistical", "temporal", "comparative"}:
        score += 1.25
    return round(score, 3)


async def fast_extract_claims(
    text: str,
    extractor: ClaimExtractor,
    on_progress: ProgressCallback = None,
) -> dict:
    if len(text) > 5000:
        scaled = await process_batches(text, extractor=extractor, claim_limit=MAX_CLAIMS * 2, on_progress=on_progress)
        claims = scaled["claims"]
        scaling = {k: v for k, v in scaled.items() if k != "claims"}
    else:
        claims = await extractor(text)
        scaling = {"chunk_count": 1, "batch_count": 1, "estimated_tokens": max(1, len(text) // 4)}

    ranked = sorted(
        [{**claim, "priority_score": _priority_score(claim)} for claim in claims],
        key=lambda claim: claim.get("priority_score", 0),
        reverse=True,
    )

    top_claims = []
    for index, claim in enumerate(ranked[:MAX_CLAIMS], start=1):
        item = dict(claim)
        item["id"] = index
        top_claims.append(item)

    if on_progress:
        on_progress(
            {
                "stage": "fast.extract",
                "selected_claims": len(top_claims),
                "discarded_claims": max(0, len(ranked) - len(top_claims)),
            }
        )

    return {
        "claims": top_claims,
        "scaling": scaling,
        "discarded_claims": max(0, len(ranked) - len(top_claims)),
    }


async def parallel_search(
    claims: list[dict],
    search_fn: Searcher,
    max_workers: int = 5,
    on_progress: ProgressCallback = None,
) -> dict[int, list[dict]]:
    results: dict[int, list[dict]] = {}
    semaphore = asyncio.Semaphore(max_workers)

    async def run_search(claim: dict) -> tuple[int, list[dict]]:
        async with semaphore:
            evidence = await search_fn(claim)
            if on_progress:
                on_progress(
                    {
                        "stage": "fast.search",
                        "claim_id": claim["id"],
                        "source_count": len(evidence),
                    }
                )
            return claim["id"], evidence

    for claim_id, evidence in await asyncio.gather(*[run_search(claim) for claim in claims]):
        results[claim_id] = evidence
    return results


def progressive_report(claims: list[dict], verdicts: list[dict], truth_battles: list[dict]) -> dict:
    quick_verdicts = verdicts[: min(3, len(verdicts))]
    source_count = sum(len(verdict.get("sources", [])) for verdict in verdicts)
    confirmed = sum(1 for verdict in verdicts if verdict.get("verdict") == "TRUE")
    falsehoods = sum(1 for verdict in verdicts if verdict.get("verdict") == "FALSE")

    return {
        "quick_verdict": {
            "claims_checked": len(quick_verdicts),
            "headline": f"{confirmed} confirmed, {falsehoods} disproven",
        },
        "evidence_phase": {
            "claims_total": len(claims),
            "sources_found": source_count,
        },
        "full_report": {
            "truth_battles": len(truth_battles),
            "debates_completed": sum(1 for battle in truth_battles if battle.get("winner")),
        },
    }


async def fast_verify(
    text: str,
    extractor: ClaimExtractor,
    search_fn: Searcher,
    verify_fn: Verifier,
    debate_fn: Callable[[list[dict]], Awaitable[list[dict]]],
    on_progress: ProgressCallback = None,
) -> dict:
    started_at = time.perf_counter()
    extracted = await fast_extract_claims(text, extractor, on_progress=on_progress)
    claims = extracted["claims"]
    search_results = await parallel_search(claims, search_fn=search_fn, on_progress=on_progress)

    verdicts: list[dict] = []
    for claim in claims:
        verdicts.append(await verify_fn(claim, search_results.get(claim["id"], [])))

    truth_battles = await debate_fn(verdicts)
    return {
        "claims": claims,
        "search_results": search_results,
        "verdicts": verdicts,
        "truth_battles": truth_battles,
        "progressive_report": progressive_report(claims, verdicts, truth_battles),
        "elapsed_seconds": round(time.perf_counter() - started_at, 2),
    }

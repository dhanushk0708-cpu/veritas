"""
Live misinformation radar.
"""

from __future__ import annotations

import re
import time

import tools


RADAR_QUERIES = [
    "trending misinformation India",
    "viral false claim public safety",
    "fact check breaking rumor election economy health",
]


def detect_misinformation(claim_text: str) -> dict:
    lowered = claim_text.lower()
    score = 30
    flags: list[str] = []

    keyword_groups = {
        "public_safety": ["earthquake", "warning", "tsunami", "attack", "explosion"],
        "finance": ["upi", "bank", "tax", "currency", "jobs", "salary"],
        "health": ["vaccine", "virus", "hospital", "cancer", "outbreak"],
        "governance": ["ban", "law", "government", "election", "president"],
    }

    sector = "general"
    for label, keywords in keyword_groups.items():
        if any(keyword in lowered for keyword in keywords):
            score += 18
            sector = label
            flags.append(label.replace("_", " "))
            break

    if any(token in lowered for token in ["today", "tomorrow", "urgent", "immediately", "breaking"]):
        score += 14
        flags.append("urgency language")

    if re.search(r"\b\d+(?:\.\d+)?%?\b", claim_text):
        score += 8
        flags.append("numerical certainty")

    if len(claim_text) < 110:
        score += 6
        flags.append("short viral framing")

    return {
        "sector": sector,
        "risk_score": min(score, 100),
        "signals": flags,
    }


def rank_risk(claims: list[dict]) -> list[dict]:
    return sorted(claims, key=lambda item: item.get("risk_score", 0), reverse=True)


async def fetch_trending_claims(limit: int = 6) -> list[dict]:
    items: list[dict] = []
    seen: set[str] = set()

    for query in RADAR_QUERIES:
        results = await tools.search_tavily(query, max_results=4)
        if not results:
            results = await tools.search_duckduckgo(query, max_results=4)

        for result in results:
            claim = (result.get("title") or result.get("snippet") or "").strip()
            if not claim:
                continue
            key = claim.lower()
            if key in seen:
                continue
            seen.add(key)
            signals = detect_misinformation(claim)
            items.append(
                {
                    "id": f"radar-{len(items) + 1}",
                    "claim": claim,
                    "source_url": result.get("url", ""),
                    "source": tools.extract_domain(result.get("url", "")),
                    "timestamp": time.time(),
                    **signals,
                }
            )

    return rank_risk(items)[:limit]

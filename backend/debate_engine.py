"""
Truth battle arena for transparent, round-based verification debates.
"""

from __future__ import annotations

from typing import Iterable


PROSECUTOR = {
    "name": "Prosecutor",
    "title": "Misinformation Hunter",
    "accent": "rose",
}

DEFENDER = {
    "name": "Defender",
    "title": "Context Guardian",
    "accent": "cyan",
}


def _pick_excerpt(sources: Iterable[dict], fallback: str) -> str:
    for source in sources:
        snippet = source.get("snippet") or source.get("title")
        if snippet:
            return snippet[:180]
    return fallback


def _confidence_target(verdict: str, confidence: float) -> float:
    if verdict == "FALSE":
        return max(0.1, 1 - confidence)
    return min(0.95, confidence)


def run_truth_battle(verdict: dict, rounds: int = 3) -> dict:
    claim = verdict.get("claim", {})
    sources = verdict.get("sources", [])
    contradicting = [source for source in sources if source.get("stance") == "contradicts"]
    supporting = [source for source in sources if source.get("stance") == "supports"]
    neutral = [source for source in sources if source.get("stance") not in {"supports", "contradicts"}]

    prosecutor_text = _pick_excerpt(
        contradicting or neutral,
        "Evidence gaps and contradictory reporting weaken the claim.",
    )
    defender_text = _pick_excerpt(
        supporting or neutral,
        "There is still supporting context that prevents an instant dismissal.",
    )

    initial_confidence = 0.5
    final_confidence = round(_confidence_target(verdict.get("verdict", "UNVERIFIABLE"), verdict.get("confidence", 0.5)), 2)
    step = (final_confidence - initial_confidence) / max(rounds, 1)

    history = []
    current = initial_confidence
    for round_index in range(1, rounds + 1):
        current = round(initial_confidence + step * round_index, 2)
        history.append(
            {
                "round": round_index,
                "prosecutor": {
                    **PROSECUTOR,
                    "argument": prosecutor_text,
                },
                "defender": {
                    **DEFENDER,
                    "argument": defender_text,
                },
                "confidence_after_round": current,
            }
        )

    winner = "Prosecutor" if verdict.get("verdict") in {"FALSE", "PARTIALLY TRUE"} else "Defender"
    if verdict.get("verdict") == "UNVERIFIABLE":
        winner = "Stalemate"

    return {
        "claim_id": claim.get("id"),
        "claim_text": claim.get("text", ""),
        "winner": winner,
        "final_confidence": final_confidence,
        "rounds": history,
        "verdict": verdict.get("verdict", "UNVERIFIABLE"),
    }


async def run_truth_battles(verdicts: list[dict], rounds: int = 3) -> list[dict]:
    return [run_truth_battle(verdict, rounds=rounds) for verdict in verdicts]

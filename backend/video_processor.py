"""
YouTube-first video URL ingestion for transcript-based verification.
"""

from __future__ import annotations

import asyncio
import re
from typing import Awaitable, Callable, Optional
from urllib.parse import parse_qs, urlparse

import httpx

from scaling_engine import process_batches

try:
    from youtube_transcript_api import YouTubeTranscriptApi
    from youtube_transcript_api._errors import (
        NoTranscriptFound,
        TranscriptsDisabled,
        VideoUnavailable,
    )

    HAS_YOUTUBE_TRANSCRIPT = True
except Exception:
    YouTubeTranscriptApi = None
    NoTranscriptFound = TranscriptsDisabled = VideoUnavailable = Exception
    HAS_YOUTUBE_TRANSCRIPT = False


ClaimExtractor = Callable[[str], Awaitable[list[dict]]]


def youtube_runtime_status() -> dict:
    return {
        "youtube_transcript_api_installed": HAS_YOUTUBE_TRANSCRIPT,
    }


def parse_youtube_url(url: str) -> Optional[str]:
    try:
        parsed = urlparse(url.strip())
    except Exception:
        return None

    host = (parsed.hostname or "").lower()
    path = parsed.path.strip("/")
    if host in {"youtu.be"}:
        return path or None
    if host.endswith("youtube.com"):
        if path == "watch":
            return parse_qs(parsed.query).get("v", [None])[0]
        if path.startswith("shorts/"):
            return path.split("/", 1)[1] or None
        if path.startswith("embed/"):
            return path.split("/", 1)[1] or None
    return None


async def fetch_youtube_metadata(url: str) -> dict:
    metadata = {
        "title": "",
        "author_name": "",
        "provider_name": "YouTube",
        "thumbnail_url": "",
        "description": "",
    }
    endpoint = "https://www.youtube.com/oembed"
    params = {"url": url, "format": "json"}
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.get(endpoint, params=params)
            response.raise_for_status()
            data = response.json()
        metadata.update(
            {
                "title": data.get("title", ""),
                "author_name": data.get("author_name", ""),
                "provider_name": data.get("provider_name", "YouTube"),
                "thumbnail_url": data.get("thumbnail_url", ""),
            }
        )
    except Exception:
        pass
    return metadata


def _fetch_transcript_sync(video_id: str) -> dict:
    if not HAS_YOUTUBE_TRANSCRIPT or YouTubeTranscriptApi is None:
        return {
            "transcript_available": False,
            "language": None,
            "text": "",
            "reason": "youtube-transcript-api is not installed.",
        }

    try:
        if hasattr(YouTubeTranscriptApi, "get_transcript"):
            transcript = YouTubeTranscriptApi.get_transcript(video_id, languages=["en", "en-US", "hi", "es"])
        else:
            api = YouTubeTranscriptApi()
            transcript = api.fetch(video_id, languages=["en", "en-US", "hi", "es"])

        parts = []
        language = None
        for item in transcript:
            text = ""
            if isinstance(item, dict):
                text = str(item.get("text", "")).strip()
                language = language or item.get("language")
            else:
                text = str(getattr(item, "text", "")).strip()
                language = language or getattr(item, "language", None)
            if text:
                parts.append(text)
        return {
            "transcript_available": bool(parts),
            "language": language or "unknown",
            "text": " ".join(parts).strip(),
            "reason": "" if parts else "Transcript returned no readable text.",
        }
    except (NoTranscriptFound, TranscriptsDisabled):
        return {
            "transcript_available": False,
            "language": None,
            "text": "",
            "reason": "Transcript is not available for this YouTube video.",
        }
    except VideoUnavailable:
        return {
            "transcript_available": False,
            "language": None,
            "text": "",
            "reason": "This YouTube video is unavailable.",
        }
    except Exception as exc:
        return {
            "transcript_available": False,
            "language": None,
            "text": "",
            "reason": f"Transcript fetch failed: {exc}",
        }


async def fetch_youtube_transcript(video_id: str) -> dict:
    return await asyncio.to_thread(_fetch_transcript_sync, video_id)


def _decorate_video_claims(claims: list[dict], title: str) -> list[dict]:
    headline = re.sub(r"\s+", " ", title).strip()
    decorated: list[dict] = []
    for claim in claims:
        item = dict(claim)
        item["claim_origin"] = "video_transcript"
        item["source_hint"] = "YouTube"
        search_hints = [item.get("text", "")]
        if headline:
            search_hints.append(f'{item.get("text", "")} {headline}')
            if len(headline) <= 100:
                search_hints.append(f'"{headline}"')
        item["search_hints"] = [hint for hint in dict.fromkeys(h for h in search_hints if h)]
        decorated.append(item)
    return decorated


async def extract_claims_from_video_url(url: str, extractor: ClaimExtractor) -> dict:
    video_id = parse_youtube_url(url)
    metadata = await fetch_youtube_metadata(url)

    if not video_id:
        return {
            "video_source_url": url,
            "video_platform": "youtube",
            "video_title": metadata.get("title", ""),
            "transcript_available": False,
            "transcript_language": None,
            "video_claim_origin": "none",
            "text": "",
            "claims": [],
            "scaling": {"chunk_count": 0, "batch_count": 0, "estimated_tokens": 0},
            "extraction_notes": ["Invalid or unsupported YouTube URL."],
        }

    transcript = await fetch_youtube_transcript(video_id)
    transcript_text = transcript.get("text", "")
    notes = []
    if transcript.get("reason"):
        notes.append(transcript["reason"])

    if not transcript_text:
        return {
            "video_source_url": url,
            "video_platform": "youtube",
            "video_title": metadata.get("title", ""),
            "transcript_available": False,
            "transcript_language": transcript.get("language"),
            "video_claim_origin": "none",
            "text": "",
            "claims": [],
            "scaling": {"chunk_count": 0, "batch_count": 0, "estimated_tokens": 0},
            "extraction_notes": notes or ["Transcript unavailable, so VERITAS is holding the verdict."],
        }

    analysis_text = "\n\n".join(part for part in [metadata.get("title", ""), transcript_text] if part).strip()
    if len(analysis_text) > 4500:
        scaled = await process_batches(analysis_text, extractor=extractor, claim_limit=12)
        claims = scaled["claims"]
        scaling = {k: v for k, v in scaled.items() if k != "claims"}
    else:
        claims = await extractor(analysis_text)
        scaling = {"chunk_count": 1, "batch_count": 1, "estimated_tokens": max(1, len(analysis_text) // 4)}

    claims = _decorate_video_claims(claims, metadata.get("title", ""))
    notes.append(f"Recovered {len(transcript_text)} transcript characters.")

    return {
        "video_source_url": url,
        "video_platform": "youtube",
        "video_title": metadata.get("title", ""),
        "transcript_available": True,
        "transcript_language": transcript.get("language"),
        "video_claim_origin": "video_transcript",
        "text": analysis_text,
        "claims": claims,
        "scaling": scaling,
        "extraction_notes": notes,
    }

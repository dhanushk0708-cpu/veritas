"""
VERITAS verification pipeline with scaling, OCR ingestion, fast mode, and truth battles.
"""

from __future__ import annotations

import asyncio
import time
import traceback
from typing import Any, Callable, Optional, TypedDict

import agents
import tools
from config import SELF_AUDIT_TEST_CLAIMS
from debate_engine import run_truth_battles
from fast_engine import MAX_CLAIMS, fast_extract_claims, parallel_search, progressive_report
from media_processor import extract_claims_from_image
from scaling_engine import merge_claims, process_batches
from video_processor import extract_claims_from_video_url


class VerificationState(TypedDict, total=False):
    input_text: str
    input_url: Optional[str]
    video_url: Optional[str]
    video_platform: Optional[str]
    source_language: str
    output_language: str
    attachments: list[dict]
    fast_mode: bool
    verification_mode: str
    scraped_data: Optional[dict]
    claims: list[dict]
    search_results: dict[int, list[dict]]
    verdicts: list[dict]
    cognitive_biases: list[dict]
    ai_text_detection: dict
    media_forensics: list[dict]
    self_audit_results: list[dict]
    overall_score: float
    report: dict
    stream_messages: list[dict]
    errors: list[str]
    scaling: dict
    extracted_media: list[dict]
    truth_battles: list[dict]
    video_intel: list[dict]
    started_at: float
    provider_status: dict


class StreamMessageQueue:
    def __init__(self):
        self._queue: asyncio.Queue[dict] = asyncio.Queue()
        self._history: list[dict] = []

    def put(self, category: str, message: str):
        item = {
            "type": "stream",
            "category": category,
            "message": message,
            "timestamp": time.time(),
        }
        self._history.append(item)
        try:
            self._queue.put_nowait(item)
        except asyncio.QueueFull:
            pass

    def drain(self) -> list[dict]:
        items: list[dict] = []
        while not self._queue.empty():
            try:
                items.append(self._queue.get_nowait())
            except asyncio.QueueEmpty:
                break
        return items

    @property
    def history(self) -> list[dict]:
        return list(self._history)


_active_queues: dict[str, StreamMessageQueue] = {}


def get_message_queue(job_id: str) -> Optional[StreamMessageQueue]:
    return _active_queues.get(job_id)


def create_message_queue(job_id: str) -> StreamMessageQueue:
    queue = StreamMessageQueue()
    _active_queues[job_id] = queue
    return queue


def remove_message_queue(job_id: str):
    _active_queues.pop(job_id, None)


def _message(category: str, message: str) -> dict:
    return {
        "type": "stream",
        "category": category,
        "message": message,
        "timestamp": time.time(),
    }


def _emit(state: dict, category: str, message: str):
    item = _message(category, message)
    state.setdefault("stream_messages", []).append(item)
    queue = state.get("_queue")
    if queue:
        queue.put(category, message)


async def _prepare_input(state: dict) -> dict:
    input_text = state.get("input_text", "")
    input_url = state.get("input_url")
    video_url = state.get("video_url")
    video_platform = state.get("video_platform", "youtube")
    source_language = state.get("source_language", "en")
    attachments = state.get("attachments", [])
    scraped_data = None
    media_forensics: list[dict] = []
    extracted_media: list[dict] = []
    video_intel: list[dict] = []

    if input_url:
        _emit(state, "INPUT", f"Scraping source article: {input_url}")
        try:
            scraped_data = await tools.scrape_url(input_url)
            scraped_text = scraped_data.get("text", "")
            if scraped_text:
                input_text = scraped_text
                _emit(state, "INPUT", f"Article captured: {len(input_text)} characters")
        except Exception as exc:
            state.setdefault("errors", []).append(f"Scrape failed: {exc}")
            _emit(state, "ERROR", f"Scrape failed: {exc}")

    if video_url:
        _emit(state, "MEDIA", f"Fetching {video_platform or 'video'} transcript and metadata")
        try:
            video_result = await extract_claims_from_video_url(video_url, agents.extract_claims)
            video_intel.append(video_result)
            extracted_media.append(
                {
                    "name": video_result.get("video_title") or "video",
                    "kind": "video_url",
                    "text": video_result.get("text", ""),
                    "claims": video_result.get("claims", []),
                    "scaling": video_result.get("scaling", {}),
                    "source_hint": "YouTube",
                    "claim_origin": video_result.get("video_claim_origin", "none"),
                }
            )
            verdict = "TRANSCRIPT_READY" if video_result.get("transcript_available") else "TRANSCRIPT_UNAVAILABLE"
            media_forensics.append(
                {
                    "name": video_result.get("video_title") or video_url,
                    "kind": "video_url",
                    "mime_type": "text/uri-list",
                    "verdict": verdict,
                    "ai_probability": 0,
                    "ocr_confidence": 0,
                    "media_type": "video_url",
                    "vision_used": False,
                    "text_recovery_mode": "transcript" if video_result.get("transcript_available") else "no_transcript",
                    "extraction_notes": video_result.get("extraction_notes", []),
                    "notes": " ".join(video_result.get("extraction_notes", [])) or "Video URL ingested for transcript-based verification.",
                }
            )
            if video_result.get("text") and not input_text:
                input_text = video_result["text"][:8000]
            _emit(
                state,
                "MEDIA",
                f"{video_result.get('video_title') or 'Video'}: "
                + ("transcript ready" if video_result.get("transcript_available") else "transcript unavailable"),
            )
        except Exception as exc:
            state.setdefault("errors", []).append(f"Video verification intake failed: {exc}")
            media_forensics.append(
                {
                    "name": video_url,
                    "kind": "video_url",
                    "mime_type": "text/uri-list",
                    "verdict": "VIDEO_INTAKE_FAILED",
                    "ai_probability": 0,
                    "notes": str(exc),
                }
            )
            _emit(state, "ERROR", f"Video intake failed: {exc}")

    if attachments:
        _emit(state, "MEDIA", f"Processing {len(attachments)} media attachment(s)")

    for attachment in attachments:
        kind = attachment.get("kind", "image")
        name = attachment.get("name", "attachment")
        mime_type = attachment.get("mime_type", "")

        if kind not in {"image", "screenshot"}:
            media_forensics.append(
                {
                    "name": name,
                    "kind": kind,
                    "mime_type": mime_type,
                    "verdict": "INGESTED",
                    "ai_probability": 0,
                    "notes": "Attachment stored for analyst review.",
                }
            )
            _emit(state, "MEDIA", f"{name}: ingested as {kind}")
            continue

        try:
            extracted = await extract_claims_from_image(
                attachment["data"],
                agents.extract_claims,
                vision_extractor=agents.extract_visual_claims,
                image_kind=kind,
            )
            extracted_media.append(
                {
                    "name": name,
                    "kind": kind,
                    "text": extracted["text"],
                    "claims": extracted["claims"],
                    "scaling": extracted["scaling"],
                    "media_type": extracted.get("media_type"),
                    "source_hint": extracted.get("source_hint"),
                }
            )
            extraction_notes = extracted.get("extraction_notes", [])
            if extracted.get("text"):
                input_text = f"{input_text}\n\n[OCR:{name}]\n{extracted['text']}".strip()
            forensic_verdict = (
                "HYBRID_COMPLETE"
                if extracted.get("vision_used") and extracted.get("text")
                else "VISION_COMPLETE"
                if extracted.get("vision_used")
                else "OCR_COMPLETE"
                if extracted.get("text")
                else "INSUFFICIENT_TEXT_RECOVERY"
            )
            media_forensics.append(
                {
                    "name": name,
                    "kind": kind,
                    "mime_type": mime_type,
                    "verdict": forensic_verdict,
                    "ai_probability": 0,
                    "ocr_confidence": extracted.get("ocr_confidence", 0),
                    "media_type": extracted.get("media_type"),
                    "vision_used": extracted.get("vision_used", False),
                    "text_recovery_mode": extracted.get("text_recovery_mode"),
                    "extraction_notes": extraction_notes,
                    "notes": " ".join(extraction_notes) or f"Recovered {len(extracted['claims'])} claims from media.",
                }
            )
            _emit(
                state,
                "MEDIA",
                f"{name}: {extracted.get('text_recovery_mode', 'recovery')} recovered {len(extracted.get('claims', []))} claims",
            )
        except Exception as exc:
            media_forensics.append(
                {
                    "name": name,
                    "kind": kind,
                    "mime_type": mime_type,
                    "verdict": "OCR_FAILED",
                    "ai_probability": 0,
                    "notes": str(exc),
                }
            )
            state.setdefault("errors", []).append(f"{name} OCR failed: {exc}")
            _emit(state, "ERROR", f"{name} OCR failed: {exc}")

    if source_language and source_language not in {"en", "auto"} and input_text:
        _emit(state, "INPUT", f"Translating from {source_language} to English")
        try:
            input_text = await agents.translate_text(input_text, source_language, "en")
        except Exception as exc:
            state.setdefault("errors", []).append(f"Translation failed: {exc}")
            _emit(state, "ERROR", f"Translation failed: {exc}")
    elif source_language == "auto" and input_text:
        try:
            detected = await agents.detect_language(input_text[:500])
            source_language = detected
            _emit(state, "INPUT", f"Detected language: {detected}")
            if detected != "en":
                input_text = await agents.translate_text(input_text, detected, "en")
                _emit(state, "INPUT", "Translated to English for evidence search")
        except Exception:
            source_language = "en"

    _emit(state, "INPUT", f"Input ready: {len(input_text)} characters in analysis queue")
    return {
        "input_text": input_text,
        "scraped_data": scraped_data,
        "source_language": source_language,
        "media_forensics": media_forensics,
        "extracted_media": extracted_media,
        "video_intel": video_intel,
    }


async def _extract_claims(state: dict) -> dict:
    input_text = state.get("input_text", "")
    fast_mode = state.get("fast_mode", True)
    verification_mode = state.get("verification_mode", "deep")
    extracted_media = state.get("extracted_media", [])

    _emit(state, "EXTRACT", "Building claim map")

    try:
        if verification_mode == "fast" or fast_mode:
            result = await fast_extract_claims(input_text, extractor=agents.extract_claims)
            claims = result["claims"]
            scaling = result["scaling"]
            discarded = result.get("discarded_claims", 0)
            _emit(state, "FAST", f"Fast mode enabled: prioritised top {len(claims)} claims, dropped {discarded}")
        elif verification_mode == "deep" and len(input_text) > 2500:
            result = await process_batches(input_text, extractor=agents.extract_claims, claim_limit=24)
            claims = result["claims"]
            scaling = {k: v for k, v in result.items() if k != "claims"}
            _emit(state, "SCALE", f"Deep mode: split into {scaling['chunk_count']} chunks across {scaling['batch_count']} batches")
        elif len(input_text) > 5000:
            result = await process_batches(input_text, extractor=agents.extract_claims, claim_limit=18)
            claims = result["claims"]
            scaling = {k: v for k, v in result.items() if k != "claims"}
            _emit(state, "SCALE", f"Balanced mode: split into {scaling['chunk_count']} chunks across {scaling['batch_count']} batches")
        else:
            claims = await agents.extract_claims(input_text)
            scaling = {"chunk_count": 1, "batch_count": 1, "estimated_tokens": max(1, len(input_text) // 4)}

        media_claims = [claim for media in extracted_media for claim in media.get("claims", [])]
        if media_claims:
            claims = merge_claims([claims, media_claims], claim_limit=MAX_CLAIMS if fast_mode else 18)
            _emit(state, "MEDIA", f"Merged {len(media_claims)} OCR-derived claims into the case file")

        for claim in claims:
            preview = claim["text"][:96]
            _emit(state, "EXTRACT", f'Claim {claim["id"]}: {preview}')
    except Exception as exc:
        state.setdefault("errors", []).append(f"Claim extraction failed: {exc}")
        _emit(state, "ERROR", f"Claim extraction failed: {exc}")
        traceback.print_exc()
        claims = []
        scaling = {"chunk_count": 0, "batch_count": 0, "estimated_tokens": 0}

    return {"claims": claims, "scaling": scaling}


async def _search_single_claim(claim: dict, verification_mode: str = "deep") -> list[dict]:
    all_results: list[dict] = []
    providers_used: set[str] = set()
    generated_queries = await agents.generate_search_queries(claim["text"])
    queries = list(dict.fromkeys([*(claim.get("search_hints", []) or []), *generated_queries]))
    query_limit = {"fast": 2, "balanced": 3, "deep": 4}.get(verification_mode, 3)
    for query in queries[:query_limit]:
        try:
            results = await tools.search_tavily(query, max_results=4)
        except Exception:
            results = []
        if results:
            providers_used.add("tavily")
            results = [{**result, "search_provider": "tavily"} for result in results]
        if not results:
            results = await tools.search_duckduckgo(query, max_results=4)
            if results:
                providers_used.add("duckduckgo")
                results = [{**result, "search_provider": "duckduckgo"} for result in results]
        all_results.extend(results)

    if not all_results:
        fallback_query = f'"{claim["text"]}"'
        fallback_results = await tools.search_duckduckgo(fallback_query, max_results=6)
        if fallback_results:
            providers_used.add("duckduckgo")
            fallback_results = [{**result, "search_provider": "duckduckgo"} for result in fallback_results]
        all_results.extend(fallback_results)

    deduped: list[dict] = []
    seen: set[str] = set()
    for result in all_results:
        url = result.get("url", "")
        if not url or url in seen:
            continue
        seen.add(url)
        deduped.append(result)
    normalized = await agents.normalize_search_results(claim["text"], deduped[:8], verification_mode=verification_mode)
    if providers_used:
        provider_label = " + ".join(sorted(providers_used))
        normalized = [{**item, "search_provider": item.get("search_provider", provider_label)} for item in normalized]
    if normalized:
        return normalized[:8]

    claim_domain = agents.classify_claim_domain(claim["text"])
    rescue_queries = [
        claim["text"],
        f'"{claim["text"]}"',
        f"{claim['text']} official source",
        f"{claim['text']} britannica",
    ]
    if claim_domain == "politics":
        rescue_queries.extend([
            f"{claim['text']} site:gov.in",
            f"{claim['text']} site:india.gov.in",
            f"{claim['text']} site:britannica.com",
            f"{claim['text']} site:bbc.com",
        ])
    elif claim_domain == "health":
        rescue_queries.extend([
            f"{claim['text']} site:nih.gov",
            f"{claim['text']} site:cdc.gov",
            f"{claim['text']} site:scientificamerican.com",
        ])
    elif claim_domain == "finance":
        rescue_queries.extend([
            f"{claim['text']} site:worldbank.org",
            f"{claim['text']} site:imf.org",
            f"{claim['text']} site:reuters.com",
        ])
    rescue_results: list[dict] = []
    for query in dict.fromkeys(rescue_queries):
        results = await tools.search_duckduckgo(query, max_results=5)
        if results:
            rescue_results.extend({**result, "search_provider": "duckduckgo"} for result in results)
        if len(rescue_results) >= 6:
            break

    rescue_deduped: list[dict] = []
    seen_rescue_urls: set[str] = set()
    for result in rescue_results:
        url = result.get("url", "")
        if not url or url in seen_rescue_urls:
            continue
        seen_rescue_urls.add(url)
        rescue_deduped.append(result)

    normalized = await agents.normalize_search_results(claim["text"], rescue_deduped[:8], verification_mode=verification_mode)
    normalized = [{**item, "search_provider": item.get("search_provider", "duckduckgo")} for item in normalized]
    return normalized[:8]


async def _search_evidence(state: dict) -> dict:
    claims = state.get("claims", [])
    verification_mode = state.get("verification_mode", "deep")
    if not claims:
        return {"search_results": {}}

    _emit(state, "SEARCH", f"Searching for evidence across {len(claims)} claims")

    async def search_fn(claim: dict) -> list[dict]:
        _emit(state, "SEARCH", f'Checking official sources for claim {claim["id"]}')
        results = await _search_single_claim(claim, verification_mode=verification_mode)
        _emit(state, "SEARCH", f'Cross-checking independent media for claim {claim["id"]}')
        return results

    search_results = await parallel_search(claims, search_fn=search_fn, on_progress=None)
    active_providers: set[str] = set()

    total_sources = 0
    for claim in claims:
        evidence = search_results.get(claim["id"], [])
        total_sources += len(evidence)
        for source in evidence:
            provider = source.get("search_provider")
            if provider:
                active_providers.add(provider)
        for source in evidence[:3]:
            domain = tools.extract_domain(source.get("url", ""))
            authority = tools.score_source_authority(source.get("url", ""))
            source_type = source.get("source_type", "secondary")
            _emit(state, "SOURCE", f'Claim {claim["id"]}: {domain or "unknown"} authority {authority:.2f} [{source_type}]')
        if not evidence:
            _emit(state, "VERIFY", f'Claim {claim["id"]}: insufficient evidence, holding verdict until stronger sources appear')
    _emit(state, "SEARCH", f"Source sweep complete: {total_sources} sources found")
    return {"search_results": search_results, "active_search_providers": sorted(active_providers)}


async def _verify_claims(state: dict) -> dict:
    claims = state.get("claims", [])
    search_results = state.get("search_results", {})
    verification_mode = state.get("verification_mode", "deep")
    verdicts: list[dict] = []

    if not claims:
        return {"verdicts": verdicts}

    _emit(state, "VERIFY", "Running verification and evidence weighting")

    for claim in claims:
        claim_id = claim["id"]
        claim_text = claim["text"]
        evidence = search_results.get(claim_id, [])

        try:
            _emit(state, "VERIFY", f'Looking for contradictory evidence on claim {claim_id}')
            verification = await agents.verify_claim_with_evidence(
                claim_text,
                evidence,
                verification_mode=verification_mode,
            )
            verdict = verification.get("verdict", "UNVERIFIABLE")
            confidence = float(verification.get("confidence", 0.5))
            sources = verification.get("sources", [])
            surgery = None
            temporal_analysis = None

            if verdict in {"FALSE", "PARTIALLY TRUE"}:
                surgery = await agents.generate_claim_surgery(claim_text, sources, verdict)
            if claim.get("is_temporal"):
                temporal_analysis = await agents.analyze_temporal_sensitivity(claim_text)

            evidence_quality = agents.calculate_evidence_quality_score(sources)
            decision_reason = verification.get("decision_reason", "")
            if claim.get("decision_note"):
                decision_reason = f"{decision_reason} {claim['decision_note']}".strip()
            verdict_data = {
                "claim": claim,
                "verdict": verdict,
                "confidence": confidence,
                "bayesian_trail": verification.get("bayesian_trail", []),
                "sources": sources,
                "surgery": surgery,
                "temporal_analysis": temporal_analysis,
                "cascade_warning": None,
                "consensus": verification.get("consensus", {}),
                "evidence_quality": evidence_quality,
                "reasoning": verification.get("gemini_reasoning", ""),
                "needs_more_evidence": verification.get("needs_more_evidence", False),
                "supporting_sources_count": verification.get("supporting_sources_count", 0),
                "contradicting_sources_count": verification.get("contradicting_sources_count", 0),
                "official_source_used": verification.get("official_source_used", False),
                "evidence_tier": verification.get("evidence_tier", evidence_quality.get("quality_grade", "weak")),
                "provider_path": verification.get("provider_path", ""),
                "decision_reason": decision_reason,
            }
            verdicts.append(verdict_data)

            _emit(
                state,
                "VERIFY",
                f'[{len(verdicts)}/{len(claims)}] Claim {claim_id} -> {verdict} at {round(confidence * 100)}%',
            )
            if verification.get("needs_more_evidence"):
                _emit(state, "VERIFY", f'Claim {claim_id}: insufficient evidence, holding verdict')
        except Exception as exc:
            state.setdefault("errors", []).append(f"Verification failed for claim {claim_id}: {exc}")
            _emit(state, "ERROR", f"Verification failed for claim {claim_id}: {exc}")
            verdicts.append(
                {
                    "claim": claim,
                    "verdict": "UNVERIFIABLE",
                    "confidence": 0.5,
                    "bayesian_trail": [],
                    "sources": [],
                    "surgery": None,
                    "temporal_analysis": None,
                    "cascade_warning": None,
                    "consensus": {},
                    "evidence_quality": {},
                    "reasoning": "",
                    "needs_more_evidence": True,
                    "supporting_sources_count": 0,
                    "contradicting_sources_count": 0,
                    "official_source_used": False,
                    "evidence_tier": "weak",
                    "provider_path": "",
                    "decision_reason": "Verification failed.",
                }
            )

    verdicts = agents.analyze_claim_cascade(claims, verdicts)
    return {"verdicts": verdicts}


async def _run_parallel_analyses(state: dict) -> dict:
    input_text = state.get("input_text", "")
    tasks = [
        agents.detect_cognitive_biases(input_text),
        agents.detect_ai_text_combined(input_text, tools.calculate_ai_text_statistics(input_text)),
        agents.run_self_audit(SELF_AUDIT_TEST_CLAIMS),
    ]
    cognitive_biases: list[dict] = []
    ai_text_detection: dict = {}
    self_audit_results: list[dict] = []

    try:
        cognitive_biases, ai_text_detection, self_audit_results = await asyncio.gather(*tasks)
        _emit(state, "BIAS", f"Detected {len(cognitive_biases)} manipulation markers")
        _emit(state, "AI", f"AI-text probability {ai_text_detection.get('overall_score', 0)}%")
        _emit(state, "AUDIT", f"Self-audit executed with {len(self_audit_results)} probes")
    except Exception as exc:
        state.setdefault("errors", []).append(f"Parallel analysis failed: {exc}")
        _emit(state, "ERROR", f"Parallel analysis failed: {exc}")

    return {
        "cognitive_biases": cognitive_biases,
        "ai_text_detection": ai_text_detection,
        "self_audit_results": self_audit_results,
    }


async def _truth_battle(state: dict) -> dict:
    verdicts = state.get("verdicts", [])
    truth_battles = await run_truth_battles(verdicts, rounds=3)
    for battle in truth_battles:
        _emit(
            state,
            "BATTLE",
            f'Claim {battle.get("claim_id")}: {battle.get("winner")} wins after {len(battle.get("rounds", []))} rounds',
        )
    return {"truth_battles": truth_battles}


async def _compile_report(state: dict) -> dict:
    verdicts = state.get("verdicts", [])
    verification_mode = state.get("verification_mode", "deep")
    video_intel = state.get("video_intel", [])
    media_forensics = state.get("media_forensics", [])
    true_count = sum(1 for verdict in verdicts if verdict.get("verdict") == "TRUE")
    false_count = sum(1 for verdict in verdicts if verdict.get("verdict") == "FALSE")
    partial_count = sum(1 for verdict in verdicts if verdict.get("verdict") == "PARTIALLY TRUE")
    unverifiable_count = sum(1 for verdict in verdicts if verdict.get("verdict") == "UNVERIFIABLE")
    total = len(verdicts)
    overall_score = round(((true_count + 0.5 * partial_count) / total) * 100, 1) if total else 0.0
    cascade_count = sum(1 for verdict in verdicts if verdict.get("cascade_warning"))

    summary_payload = {"verdicts": verdicts, "overall_accuracy_score": overall_score}
    try:
        summary = await agents.generate_summary(summary_payload)
    except Exception:
        summary = agents.build_structured_summary(summary_payload)

    if not verdicts and video_intel:
        first_video = video_intel[0]
        notes = " ".join(first_video.get("extraction_notes", []))
        summary = notes or "Unverifiable: the supplied video URL did not provide a usable transcript for dependable verification."
    elif not verdicts and media_forensics:
        limiting_item = next(
            (
                item
                for item in media_forensics
                if item.get("verdict") in {"INSUFFICIENT_TEXT_RECOVERY", "OCR_FAILED", "VIDEO_INTAKE_FAILED"}
            ),
            None,
        )
        if limiting_item:
            summary = limiting_item.get("notes") or "Unverifiable: VERITAS could not recover dependable text from the submitted media."

    evidence_nodes = []
    evidence_edges = []
    for verdict in verdicts:
        claim_id = verdict["claim"]["id"]
        claim_node_id = f"claim-{claim_id}"
        evidence_nodes.append(
            {
                "id": claim_node_id,
                "type": "claim",
                "label": verdict["claim"]["text"],
                "verdict": verdict["verdict"],
            }
        )
        for index, source in enumerate(verdict.get("sources", [])[:4], start=1):
            source_node_id = f"{claim_node_id}-source-{index}"
            evidence_nodes.append(
                {
                    "id": source_node_id,
                    "type": "source",
                    "label": source.get("domain") or source.get("title") or "source",
                    "stance": source.get("stance", "neutral"),
                    "url": source.get("url", ""),
                }
            )
            evidence_edges.append(
                {
                    "id": f"edge-{claim_node_id}-{source_node_id}",
                    "source": claim_node_id,
                    "target": source_node_id,
                    "label": source.get("stance", "neutral"),
                }
            )

    elapsed = round(time.perf_counter() - state.get("started_at", time.perf_counter()), 2)
    report = {
        "input_text": state.get("input_text", ""),
        "input_url": state.get("input_url"),
        "video_url": state.get("video_url"),
        "detected_language": state.get("source_language", "en"),
        "claims": state.get("claims", []),
        "verdicts": verdicts,
        "cognitive_biases": state.get("cognitive_biases", []),
        "ai_text_detection": state.get("ai_text_detection", {}),
        "media_forensics": media_forensics,
        "self_audit": state.get("self_audit_results", []),
        "overall_accuracy_score": overall_score,
        "summary": summary,
        "statistics": {
            "total_claims": total,
            "true_count": true_count,
            "false_count": false_count,
            "partial_count": partial_count,
            "unverifiable_count": unverifiable_count,
            "cascade_failures": cascade_count,
        },
        "scaling": state.get("scaling", {}),
        "verification_mode": verification_mode,
        "fast_mode": state.get("fast_mode", True),
        "fast_mode_stats": {
            "max_claims": MAX_CLAIMS,
            "elapsed_seconds": elapsed,
            "within_target": elapsed <= 50,
            "sources_found": sum(len(verdict.get("sources", [])) for verdict in verdicts),
        },
        "provider_status": state.get("provider_status", agents.get_provider_status()),
        "report_generation_mode": "structured+llm" if agents.llm_available() else "structured",
        "truth_battles": state.get("truth_battles", []),
        "progressive_report": progressive_report(state.get("claims", []), verdicts, state.get("truth_battles", [])),
        "evidence_wall": {
            "nodes": evidence_nodes,
            "edges": evidence_edges,
        },
        "video_intel": video_intel,
        "verification_timeline": state.get("stream_messages", []),
        "transparency_steps": [
            "[1/6] Extracting claims",
            "[2/6] Checking official sources",
            "[3/6] Cross-checking independent media",
            "[4/6] Looking for contradictory evidence",
            "[5/6] Compiling evidence wall",
            "[6/6] Finalizing report",
        ],
    }

    active_search_providers = state.get("active_search_providers", [])
    if active_search_providers:
        report["provider_status"]["search_provider"] = " + ".join(active_search_providers)

    _emit(state, "REPORT", f"Report compiled in {elapsed}s")
    return {"report": report, "overall_score": overall_score}


async def _run_sequential(state: dict) -> dict:
    for node in (
        _prepare_input,
        _extract_claims,
        _search_evidence,
        _verify_claims,
        _run_parallel_analyses,
        _truth_battle,
        _compile_report,
    ):
        state.update(await node(state))
    return state


async def run_verification_pipeline(
    input_text: str = "",
    input_url: Optional[str] = None,
    video_url: Optional[str] = None,
    video_platform: Optional[str] = "youtube",
    source_language: str = "en",
    output_language: str = "en",
    on_message: Optional[Callable] = None,
    job_id: Optional[str] = None,
    attachments: Optional[list[dict]] = None,
    fast_mode: bool = True,
    verification_mode: str = "deep",
) -> dict:
    queue: Optional[StreamMessageQueue] = create_message_queue(job_id) if job_id else None
    effective_mode = verification_mode or ("fast" if fast_mode else "balanced")
    effective_fast_mode = effective_mode == "fast"

    state: dict = {
        "input_text": input_text,
        "input_url": input_url,
        "video_url": video_url,
        "video_platform": video_platform,
        "source_language": source_language,
        "output_language": output_language,
        "attachments": attachments or [],
        "fast_mode": effective_fast_mode,
        "verification_mode": effective_mode,
        "scraped_data": None,
        "claims": [],
        "search_results": {},
        "verdicts": [],
        "cognitive_biases": [],
        "ai_text_detection": {},
        "media_forensics": [],
        "self_audit_results": [],
        "overall_score": 0.0,
        "report": {},
        "stream_messages": [],
        "errors": [],
        "scaling": {},
        "extracted_media": [],
        "truth_battles": [],
        "video_intel": [],
        "provider_status": agents.get_provider_status(),
        "_queue": queue,
        "started_at": time.perf_counter(),
    }

    final_state = await _run_sequential(state)

    if on_message:
        for message in final_state.get("stream_messages", []):
            if asyncio.iscoroutinefunction(on_message):
                await on_message(message)
            else:
                on_message(message)

    if job_id:
        remove_message_queue(job_id)

    return final_state.get("report", {})

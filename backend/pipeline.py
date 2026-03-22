"""
VERITAS Pipeline — LangGraph state machine for the full verification pipeline.
PHASE 3: Real-time WebSocket streaming via asyncio.Queue,
         enhanced error recovery, improved parallel processing.
"""

from __future__ import annotations

import asyncio
import time
import traceback
from typing import Any, Callable, Optional, TypedDict

try:
    from langgraph.graph import END, StateGraph
    HAS_LANGGRAPH = True
except ImportError:
    HAS_LANGGRAPH = False
    print("[WARNING] langgraph not available, using fallback sequential pipeline")

import agents
import tools
from config import SELF_AUDIT_TEST_CLAIMS


# ═══════════════════════════════════════════════════════════════════════════════
# State Definition
# ═══════════════════════════════════════════════════════════════════════════════

class VerificationState(TypedDict, total=False):
    input_text: str
    input_url: Optional[str]
    source_language: str
    output_language: str
    scraped_data: Optional[dict]
    claims: list[dict]
    search_results: dict
    verdicts: list[dict]
    cognitive_biases: list[dict]
    ai_text_detection: dict
    media_forensics: list[dict]
    self_audit_results: list[dict]
    overall_score: float
    report: dict
    evidence_quality: dict
    consensus_data: dict
    stream_messages: list[dict]
    errors: list[str]


# ═══════════════════════════════════════════════════════════════════════════════
# Phase 3: Message Queue for real-time streaming
# ═══════════════════════════════════════════════════════════════════════════════

class StreamMessageQueue:
    """Thread-safe message queue for real-time WebSocket streaming."""

    def __init__(self):
        self._queue: asyncio.Queue[dict] = asyncio.Queue()
        self._history: list[dict] = []

    def put(self, category: str, message: str):
        msg = {
            "type": "stream",
            "category": category,
            "message": message,
            "timestamp": time.time(),
        }
        self._history.append(msg)
        try:
            self._queue.put_nowait(msg)
        except asyncio.QueueFull:
            pass  # Non-blocking — drop if full

    async def get(self, timeout: float = 0.5) -> Optional[dict]:
        try:
            return await asyncio.wait_for(self._queue.get(), timeout=timeout)
        except asyncio.TimeoutError:
            return None

    @property
    def history(self) -> list[dict]:
        return list(self._history)

    def drain(self) -> list[dict]:
        """Get all pending messages without blocking."""
        messages = []
        while not self._queue.empty():
            try:
                messages.append(self._queue.get_nowait())
            except asyncio.QueueEmpty:
                break
        return messages


# Global registry for active pipeline message queues
_active_queues: dict[str, StreamMessageQueue] = {}


def get_message_queue(job_id: str) -> Optional[StreamMessageQueue]:
    """Get the message queue for a job."""
    return _active_queues.get(job_id)


def create_message_queue(job_id: str) -> StreamMessageQueue:
    """Create a message queue for a job."""
    q = StreamMessageQueue()
    _active_queues[job_id] = q
    return q


def remove_message_queue(job_id: str):
    """Remove the message queue for a completed job."""
    _active_queues.pop(job_id, None)


# ═══════════════════════════════════════════════════════════════════════════════
# Helper: add stream message (supports both list and queue)
# ═══════════════════════════════════════════════════════════════════════════════

def _msg(category: str, message: str) -> dict:
    return {
        "type": "stream",
        "category": category,
        "message": message,
        "timestamp": time.time(),
    }


def _emit(messages: list[dict], queue: Optional[StreamMessageQueue], category: str, text: str):
    """Append to message list AND push to real-time queue if available."""
    msg = _msg(category, text)
    messages.append(msg)
    if queue:
        queue.put(category, text)


# ═══════════════════════════════════════════════════════════════════════════════
# Node 1: Scrape / Prepare Input
# ═══════════════════════════════════════════════════════════════════════════════

async def node_scrape_input(state: dict) -> dict:
    messages: list[dict] = list(state.get("stream_messages", []))
    errors: list[str] = list(state.get("errors", []))
    queue = state.get("_queue")

    input_text = state.get("input_text", "")
    input_url = state.get("input_url")
    source_language = state.get("source_language", "en")
    scraped_data: Optional[dict] = None

    if input_url:
        _emit(messages, queue, "INPUT", f"Scraping URL: {input_url}")
        try:
            scraped_data = await tools.scrape_url(input_url)
            scraped_text = scraped_data.get("text", "")
            if scraped_text and len(scraped_text) > 50:
                input_text = scraped_text
                title = scraped_data.get("title", "")
                img_count = len(scraped_data.get("images", []))
                _emit(messages, queue, "INPUT",
                      f"Scraped article: \"{title}\" — {len(input_text)} chars, {img_count} images")
            else:
                _emit(messages, queue, "ERROR", "Scrape returned little text, using URL as reference")
                input_text = input_text or f"Article from {input_url}"
        except Exception as exc:
            err = f"Scrape failed: {exc}"
            errors.append(err)
            _emit(messages, queue, "ERROR", err)
            input_text = input_text or f"Article from {input_url}"

    if source_language and source_language not in ("en", "auto") and input_text:
        _emit(messages, queue, "INPUT", f"Detected language: {source_language}. Translating...")
        try:
            translated = await agents.translate_text(input_text, source_language, "en")
            _emit(messages, queue, "INPUT", f"Translation complete ({len(translated)} chars)")
            input_text = translated
        except Exception as exc:
            err = f"Translation failed: {exc}"
            errors.append(err)
            _emit(messages, queue, "ERROR", err)
    elif source_language == "auto" or not source_language:
        try:
            detected = await agents.detect_language(input_text[:500])
            source_language = detected
            _emit(messages, queue, "INPUT", f"Detected language: {detected}")
            if detected != "en":
                _emit(messages, queue, "INPUT", "Translating to English for analysis...")
                input_text = await agents.translate_text(input_text, detected, "en")
        except Exception:
            source_language = "en"

    _emit(messages, queue, "INPUT", f"Input ready — {len(input_text)} characters to analyse")

    return {
        "input_text": input_text, "scraped_data": scraped_data,
        "source_language": source_language,
        "stream_messages": messages, "errors": errors,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# Node 2: Extract Claims
# ═══════════════════════════════════════════════════════════════════════════════

async def node_extract_claims(state: dict) -> dict:
    messages = list(state.get("stream_messages", []))
    errors = list(state.get("errors", []))
    queue = state.get("_queue")
    input_text = state.get("input_text", "")

    _emit(messages, queue, "EXTRACT", "Extracting verifiable claims with dependency analysis...")

    try:
        claims = await agents.extract_claims(input_text)
        if not claims:
            _emit(messages, queue, "EXTRACT", "No verifiable claims found.")
            return {"claims": [], "stream_messages": messages, "errors": errors}

        categories: dict[str, int] = {}
        for c in claims:
            cat = c.get("category", "factual")
            categories[cat] = categories.get(cat, 0) + 1
        cat_summary = ", ".join(f"{count} {cat}" for cat, count in categories.items())
        _emit(messages, queue, "EXTRACT", f"Found {len(claims)} verifiable claims ({cat_summary})")

        deps = [c for c in claims if c.get("depends_on")]
        if deps:
            _emit(messages, queue, "DEPENDENCY", f"Identified {len(deps)} claim(s) with dependencies")
            for c in deps:
                _emit(messages, queue, "DEPENDENCY", f"  Claim {c['id']} depends on #{c['depends_on']}")

        temporals = [c for c in claims if c.get("is_temporal")]
        if temporals:
            _emit(messages, queue, "TEMPORAL", f"{len(temporals)} claim(s) are time-sensitive")

        for c in claims:
            ct = c["text"]
            display = f"  Claim {c['id']}: \"{ct[:80]}...\"" if len(ct) > 80 else f"  Claim {c['id']}: \"{ct}\""
            _emit(messages, queue, "EXTRACT", display)

    except Exception as exc:
        err = f"Claim extraction failed: {exc}"
        errors.append(err)
        _emit(messages, queue, "ERROR", err)
        traceback.print_exc()
        claims = []

    return {"claims": claims, "stream_messages": messages, "errors": errors}


# ═══════════════════════════════════════════════════════════════════════════════
# Node 3: Search Evidence
# ═══════════════════════════════════════════════════════════════════════════════

async def node_search_evidence(state: dict) -> dict:
    messages = list(state.get("stream_messages", []))
    errors = list(state.get("errors", []))
    queue = state.get("_queue")
    claims = state.get("claims", [])
    search_results: dict[str, list[dict]] = {}

    if not claims:
        _emit(messages, queue, "SEARCH", "No claims to search for.")
        return {"search_results": search_results, "stream_messages": messages, "errors": errors}

    _emit(messages, queue, "SEARCH", f"Searching evidence for {len(claims)} claims...")

    async def search_single_claim(claim: dict) -> tuple[int, list[dict]]:
        claim_id = claim["id"]
        claim_text = claim["text"]
        all_results: list[dict] = []
        try:
            queries = await agents.generate_search_queries(claim_text)
            for q_idx, query in enumerate(queries):
                results = await tools.search_tavily(query, max_results=4)
                if not results:
                    results = await tools.search_duckduckgo(query, max_results=4)
                    if results:
                        _emit(messages, queue, "SEARCH",
                              f"  Claim {claim_id}: Tavily fallback → DuckDuckGo ({len(results)} results)")
                all_results.extend(results)
        except Exception as exc:
            errors.append(f"Search failed for Claim {claim_id}: {exc}")
            _emit(messages, queue, "ERROR", f"Search failed for Claim {claim_id}: {exc}")

        seen_urls: set[str] = set()
        unique: list[dict] = []
        for r in all_results:
            url = r.get("url", "")
            if url and url not in seen_urls:
                seen_urls.add(url)
                unique.append(r)
        return claim_id, unique

    sem = asyncio.Semaphore(5)

    async def limited(claim):
        async with sem:
            return await search_single_claim(claim)

    tasks = [limited(c) for c in claims]
    results_list = await asyncio.gather(*tasks, return_exceptions=True)

    for result in results_list:
        if isinstance(result, Exception):
            errors.append(f"Search task error: {result}")
            _emit(messages, queue, "ERROR", f"Search task error: {result}")
            continue
        claim_id, results = result
        search_results[claim_id] = results
        for r in results[:3]:
            domain = tools.extract_domain(r.get("url", ""))
            authority = tools.score_source_authority(r.get("url", ""))
            _emit(messages, queue, "SOURCE", f"  Claim {claim_id}: {domain} (authority: {authority:.2f})")

    total = sum(len(v) for v in search_results.values())
    _emit(messages, queue, "SEARCH", f"Search complete: {total} sources across {len(claims)} claims")

    return {"search_results": search_results, "stream_messages": messages, "errors": errors}


# ═══════════════════════════════════════════════════════════════════════════════
# Node 4: Verify Claims (Phase 2+3 Enhanced)
# ═══════════════════════════════════════════════════════════════════════════════

async def node_verify_claims(state: dict) -> dict:
    messages = list(state.get("stream_messages", []))
    errors = list(state.get("errors", []))
    queue = state.get("_queue")
    claims = state.get("claims", [])
    search_results = state.get("search_results", {})
    verdicts: list[dict] = []

    if not claims:
        _emit(messages, queue, "VERIFY", "No claims to verify.")
        return {"verdicts": verdicts, "stream_messages": messages, "errors": errors}

    _emit(messages, queue, "VERIFY", f"Running Bayesian verification for {len(claims)} claims...")

    for claim in claims:
        claim_id = claim["id"]
        claim_text = claim["text"]
        sources = search_results.get(claim_id, search_results.get(str(claim_id), []))

        try:
            _emit(messages, queue, "VERIFY",
                  f"Verifying Claim {claim_id}: \"{claim_text[:60]}...\"" if len(claim_text) > 60
                  else f"Verifying Claim {claim_id}: \"{claim_text}\"")

            verification = await agents.verify_claim_with_evidence(claim_text, sources)
            verdict_str = verification.get("verdict", "UNVERIFIABLE")
            confidence = verification.get("confidence", 0.5)
            bayesian_trail = verification.get("bayesian_trail", [])

            for update in bayesian_trail:
                prior_val = update["prior"]
                post_val = update["posterior"]
                direction = "↑" if post_val > prior_val else "↓" if post_val < prior_val else "→"
                _emit(messages, queue, "BAYES",
                      f"  Claim {claim_id}: {prior_val:.0%} {direction} {post_val:.0%} "
                      f"({update['source']} {update['stance']}, authority: {update['authority']:.2f})")

            # Surgery
            surgery = None
            if verdict_str in ("FALSE", "PARTIALLY TRUE"):
                _emit(messages, queue, "SURGERY", f"  Claim {claim_id} is {verdict_str} — performing surgery...")
                try:
                    surgery = await agents.generate_claim_surgery(
                        claim_text, verification.get("sources", []), verdict_str)
                    corrected = surgery.get("corrected", "")
                    if corrected and corrected != claim_text:
                        _emit(messages, queue, "SURGERY",
                              f"  Corrected: \"{corrected[:100]}\"")
                except Exception as exc:
                    _emit(messages, queue, "ERROR", f"  Surgery failed: {exc}")

            # Temporal
            temporal_analysis = None
            if claim.get("is_temporal"):
                _emit(messages, queue, "TEMPORAL", f"  Claim {claim_id}: checking temporal sensitivity...")
                try:
                    temporal_analysis = await agents.analyze_temporal_sensitivity(claim_text)
                    hl = temporal_analysis.get("truth_half_life", "unknown")
                    _emit(messages, queue, "TEMPORAL", f"  Truth half-life: {hl}")
                    warning = temporal_analysis.get("freshness_warning")
                    if warning:
                        _emit(messages, queue, "TEMPORAL", f"  ⚠ {warning}")
                except Exception as exc:
                    _emit(messages, queue, "ERROR", f"  Temporal analysis failed: {exc}")

            # Evidence quality
            evidence_quality = agents.calculate_evidence_quality_score(verification.get("sources", []))

            verdict_dict = {
                "claim": claim, "verdict": verdict_str,
                "confidence": confidence, "bayesian_trail": bayesian_trail,
                "sources": verification.get("sources", []),
                "surgery": surgery, "temporal_analysis": temporal_analysis,
                "cascade_warning": None,
                "consensus": verification.get("consensus", {}),
                "evidence_quality": evidence_quality,
                "gemini_reasoning": verification.get("gemini_reasoning", ""),
            }
            verdicts.append(verdict_dict)

            emoji = {"TRUE": "✅", "FALSE": "❌", "PARTIALLY TRUE": "⚠️", "UNVERIFIABLE": "❓"}.get(verdict_str, "❓")
            grade = evidence_quality.get("quality_grade", "?")
            _emit(messages, queue, "VERDICT",
                  f"{emoji} Claim {claim_id}: {verdict_str} ({confidence:.0%}) [Evidence: {grade}]")

        except Exception as exc:
            err = f"Verification failed for Claim {claim_id}: {exc}"
            errors.append(err)
            _emit(messages, queue, "ERROR", err)
            traceback.print_exc()
            verdicts.append({
                "claim": claim, "verdict": "UNVERIFIABLE", "confidence": 0.5,
                "bayesian_trail": [], "sources": [], "surgery": None,
                "temporal_analysis": None, "cascade_warning": None,
                "consensus": {}, "evidence_quality": {}, "gemini_reasoning": "",
            })

    # Cascade check
    _emit(messages, queue, "DEPENDENCY", "Checking dependency cascades...")
    verdicts = agents.analyze_claim_cascade(claims, verdicts)
    cascade_count = sum(1 for v in verdicts if v.get("cascade_warning"))
    if cascade_count:
        _emit(messages, queue, "DEPENDENCY", f"⚠ {cascade_count} cascade failure(s) detected")
    else:
        _emit(messages, queue, "DEPENDENCY", "No cascade failures — dependencies intact")

    return {"verdicts": verdicts, "stream_messages": messages, "errors": errors}


# ═══════════════════════════════════════════════════════════════════════════════
# Node 5: Detect Cognitive Biases
# ═══════════════════════════════════════════════════════════════════════════════

async def node_detect_biases(state: dict) -> dict:
    messages = list(state.get("stream_messages", []))
    errors = list(state.get("errors", []))
    queue = state.get("_queue")
    input_text = state.get("input_text", "")

    _emit(messages, queue, "BIAS", "Scanning for cognitive bias manipulation...")

    try:
        biases = await agents.detect_cognitive_biases(input_text)
        if biases:
            biases.sort(key=lambda b: b.get("score", 0), reverse=True)
            for b in biases:
                severity = "🔴" if b.get("score", 0) >= 7 else "🟡" if b.get("score", 0) >= 4 else "🟢"
                _emit(messages, queue, "BIAS",
                      f"  {severity} {b['bias_type']} ({b.get('score',0)}/10): \"{b.get('excerpt','')[:60]}\"")
            _emit(messages, queue, "BIAS", f"Found {len(biases)} manipulation technique(s)")
        else:
            _emit(messages, queue, "BIAS", "No significant manipulation detected")
    except Exception as exc:
        errors.append(f"Bias detection failed: {exc}")
        _emit(messages, queue, "ERROR", f"Bias detection failed: {exc}")
        biases = []

    return {"cognitive_biases": biases, "stream_messages": messages, "errors": errors}


# ═══════════════════════════════════════════════════════════════════════════════
# Node 6: AI Text Detection
# ═══════════════════════════════════════════════════════════════════════════════

async def node_detect_ai_text(state: dict) -> dict:
    messages = list(state.get("stream_messages", []))
    errors = list(state.get("errors", []))
    queue = state.get("_queue")
    input_text = state.get("input_text", "")

    _emit(messages, queue, "AI-DETECT", "Running AI text detection...")

    try:
        stats = tools.calculate_ai_text_statistics(input_text)
        _emit(messages, queue, "AI-DETECT", f"  Statistical score: {stats.get('total_statistical_score', 0)}/100")

        ai_detection = await agents.detect_ai_text_combined(input_text, stats)
        final_score = ai_detection.get("overall_score", 50)
        verdict = ai_detection.get("verdict", "UNCERTAIN")

        _emit(messages, queue, "AI-DETECT", f"  Combined score: {final_score}/100 — {verdict}")

        suspicious = ai_detection.get("suspicious_passages", [])
        if suspicious:
            _emit(messages, queue, "AI-DETECT", f"  {len(suspicious)} suspicious passage(s) flagged")

    except Exception as exc:
        errors.append(f"AI text detection failed: {exc}")
        _emit(messages, queue, "ERROR", f"AI text detection failed: {exc}")
        ai_detection = {
            "overall_score": 0, "verdict": "ANALYSIS FAILED",
            "statistical_signals": {}, "llm_analysis": {},
            "per_paragraph_scores": [], "likely_model": "unknown",
            "suspicious_passages": [], "signals_found": [],
        }

    return {"ai_text_detection": ai_detection, "stream_messages": messages, "errors": errors}


# ═══════════════════════════════════════════════════════════════════════════════
# Node 7: Media Detection (Phase 3 Enhanced — reverse image search)
# ═══════════════════════════════════════════════════════════════════════════════

async def node_detect_media(state: dict) -> dict:
    messages = list(state.get("stream_messages", []))
    errors = list(state.get("errors", []))
    queue = state.get("_queue")
    scraped = state.get("scraped_data")
    forensics: list[dict] = []

    images = scraped.get("images", []) if scraped else []
    if not images:
        _emit(messages, queue, "MEDIA", "No images found to analyse")
        return {"media_forensics": forensics, "stream_messages": messages, "errors": errors}

    images = images[:5]
    _emit(messages, queue, "MEDIA", f"Analysing {len(images)} image(s) — metadata + vision + reverse search...")

    for idx, img_url in enumerate(images):
        try:
            _emit(messages, queue, "MEDIA", f"  Image {idx+1}: Extracting metadata...")
            metadata = await tools.extract_image_metadata(img_url)

            _emit(messages, queue, "MEDIA", f"  Image {idx+1}: Running AI detection + reverse search...")
            forensic = await agents.analyze_image_for_ai(img_url, metadata)
            forensics.append(forensic)

            prob = forensic.get("ai_probability", 0)
            verdict = forensic.get("verdict", "UNKNOWN")
            reverse = forensic.get("reverse_search_result", "Not checked")

            _emit(messages, queue, "MEDIA",
                  f"  Image {idx+1}: {verdict} (AI: {prob}%) | Reverse: {reverse}")
        except Exception as exc:
            err = f"Image {idx+1} failed: {exc}"
            errors.append(err)
            _emit(messages, queue, "ERROR", err)

    if forensics:
        ai_count = sum(1 for f in forensics if f.get("ai_probability", 0) > 50)
        if ai_count:
            _emit(messages, queue, "MEDIA", f"⚠ {ai_count}/{len(forensics)} image(s) may be AI-generated")
        else:
            _emit(messages, queue, "MEDIA", f"All {len(forensics)} image(s) appear authentic")

    return {"media_forensics": forensics, "stream_messages": messages, "errors": errors}


# ═══════════════════════════════════════════════════════════════════════════════
# Node 8: Self-Audit
# ═══════════════════════════════════════════════════════════════════════════════

async def node_self_audit(state: dict) -> dict:
    messages = list(state.get("stream_messages", []))
    errors = list(state.get("errors", []))
    queue = state.get("_queue")

    _emit(messages, queue, "AUDIT", "Running self-audit (Hallucination Honeypot)...")

    try:
        audit_results = await agents.run_self_audit(SELF_AUDIT_TEST_CLAIMS)
        for ar in audit_results:
            status = "✓" if ar.get("passed") else "✗"
            _emit(messages, queue, "AUDIT",
                  f"  {status} {ar.get('test_name')}: expected {ar.get('expected')}, got {ar.get('actual')}")

        passed = sum(1 for a in audit_results if a.get("passed", False))
        total = len(audit_results)
        integrity = "✓ confirmed" if passed == total else "⚠ concerns"
        _emit(messages, queue, "AUDIT", f"Self-Audit: {passed}/{total} passed — {integrity}")

    except Exception as exc:
        errors.append(f"Self-audit failed: {exc}")
        _emit(messages, queue, "ERROR", f"Self-audit failed: {exc}")
        audit_results = [{"test_name": "Error", "input_claim": "", "expected": "PASS",
                          "actual": f"ERROR: {exc}", "passed": False}]

    return {"self_audit_results": audit_results, "stream_messages": messages, "errors": errors}


# ═══════════════════════════════════════════════════════════════════════════════
# Node 9: Compile Report
# ═══════════════════════════════════════════════════════════════════════════════

async def node_compile_report(state: dict) -> dict:
    messages = list(state.get("stream_messages", []))
    errors = list(state.get("errors", []))
    queue = state.get("_queue")

    _emit(messages, queue, "REPORT", "Compiling final report...")

    verdicts = state.get("verdicts", [])
    true_count = sum(1 for v in verdicts if v.get("verdict") == "TRUE")
    partial_count = sum(1 for v in verdicts if v.get("verdict") == "PARTIALLY TRUE")
    false_count = sum(1 for v in verdicts if v.get("verdict") == "FALSE")
    unverifiable_count = sum(1 for v in verdicts if v.get("verdict") == "UNVERIFIABLE")
    cascade_count = sum(1 for v in verdicts if v.get("cascade_warning"))
    total = len(verdicts)
    overall_score = round(((true_count + 0.5 * partial_count) / total) * 100, 1) if total else 0

    try:
        summary = await agents.generate_summary({"verdicts": verdicts, "overall_accuracy_score": overall_score})
    except Exception:
        summary = f"Verified {total} claims: {true_count} true, {false_count} false. Accuracy: {overall_score}%."

    report = {
        "input_text": state.get("input_text", ""),
        "input_url": state.get("input_url"),
        "detected_language": state.get("source_language", "en"),
        "claims": state.get("claims", []),
        "verdicts": verdicts,
        "cognitive_biases": state.get("cognitive_biases", []),
        "ai_text_detection": state.get("ai_text_detection", {}),
        "media_forensics": state.get("media_forensics", []),
        "self_audit": state.get("self_audit_results", []),
        "overall_accuracy_score": overall_score,
        "summary": summary,
        "statistics": {
            "total_claims": total, "true_count": true_count,
            "false_count": false_count, "partial_count": partial_count,
            "unverifiable_count": unverifiable_count,
            "cascade_failures": cascade_count,
        },
    }

    _emit(messages, queue, "REPORT", "═" * 50)
    _emit(messages, queue, "REPORT", f"  FINAL REPORT — Accuracy: {overall_score}%")
    _emit(messages, queue, "REPORT",
          f"  {true_count} ✅ | {false_count} ❌ | {partial_count} ⚠️ | {unverifiable_count} ❓")
    if cascade_count:
        _emit(messages, queue, "REPORT", f"  ⚠ {cascade_count} cascade failure(s)")
    _emit(messages, queue, "REPORT", "═" * 50)
    _emit(messages, queue, "REPORT", "✓ Verification complete")

    return {"overall_score": overall_score, "report": report,
            "stream_messages": messages, "errors": errors}


# ═══════════════════════════════════════════════════════════════════════════════
# Parallel Analyses Wrapper
# ═══════════════════════════════════════════════════════════════════════════════

async def node_parallel_analyses(state: dict) -> dict:
    results = await asyncio.gather(
        node_detect_biases(state),
        node_detect_ai_text(state),
        node_detect_media(state),
        node_self_audit(state),
        return_exceptions=True,
    )

    merged: dict[str, Any] = {
        "cognitive_biases": [], "ai_text_detection": {},
        "media_forensics": [], "self_audit_results": [],
        "stream_messages": list(state.get("stream_messages", [])),
        "errors": list(state.get("errors", [])),
    }

    for result in results:
        if isinstance(result, Exception):
            merged["errors"].append(f"Parallel error: {result}")
            continue
        if isinstance(result, dict):
            if "cognitive_biases" in result:
                merged["cognitive_biases"] = result["cognitive_biases"]
            if "ai_text_detection" in result:
                merged["ai_text_detection"] = result["ai_text_detection"]
            if "media_forensics" in result:
                merged["media_forensics"] = result["media_forensics"]
            if "self_audit_results" in result:
                merged["self_audit_results"] = result["self_audit_results"]
            for msg in result.get("stream_messages", []):
                if msg not in merged["stream_messages"]:
                    merged["stream_messages"].append(msg)
            for err in result.get("errors", []):
                if err not in merged["errors"]:
                    merged["errors"].append(err)

    return merged


# ═══════════════════════════════════════════════════════════════════════════════
# Build & Compile Graph
# ═══════════════════════════════════════════════════════════════════════════════

def build_verification_graph():
    if not HAS_LANGGRAPH:
        return None
    graph = StateGraph(VerificationState)
    graph.add_node("scrape_input", node_scrape_input)
    graph.add_node("extract_claims", node_extract_claims)
    graph.add_node("search_evidence", node_search_evidence)
    graph.add_node("verify_claims", node_verify_claims)
    graph.add_node("parallel_analyses", node_parallel_analyses)
    graph.add_node("compile_report", node_compile_report)
    graph.set_entry_point("scrape_input")
    graph.add_edge("scrape_input", "extract_claims")
    graph.add_edge("extract_claims", "search_evidence")
    graph.add_edge("search_evidence", "verify_claims")
    graph.add_edge("verify_claims", "parallel_analyses")
    graph.add_edge("parallel_analyses", "compile_report")
    graph.add_edge("compile_report", END)
    return graph


def compile_pipeline():
    graph = build_verification_graph()
    if graph is not None:
        return graph.compile()
    return None


# ═══════════════════════════════════════════════════════════════════════════════
# Fallback Sequential Runner
# ═══════════════════════════════════════════════════════════════════════════════

async def _run_sequential(state: dict) -> dict:
    updates = await node_scrape_input(state)
    state.update(updates)
    updates = await node_extract_claims(state)
    state.update(updates)
    updates = await node_search_evidence(state)
    state.update(updates)
    updates = await node_verify_claims(state)
    state.update(updates)
    updates = await node_parallel_analyses(state)
    state.update(updates)
    updates = await node_compile_report(state)
    state.update(updates)
    return state


# ═══════════════════════════════════════════════════════════════════════════════
# Main Entry Point (Phase 3 — supports message queue)
# ═══════════════════════════════════════════════════════════════════════════════

async def run_verification_pipeline(
    input_text: str = "",
    input_url: Optional[str] = None,
    source_language: str = "en",
    output_language: str = "en",
    on_message: Optional[Callable] = None,
    job_id: Optional[str] = None,
) -> dict:
    """
    Run the full verification pipeline.
    Phase 3: Supports job_id for real-time message queue streaming.
    """
    # Create message queue for real-time streaming if job_id provided
    queue: Optional[StreamMessageQueue] = None
    if job_id:
        queue = create_message_queue(job_id)

    initial_state: dict = {
        "input_text": input_text,
        "input_url": input_url,
        "source_language": source_language,
        "output_language": output_language,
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
        "_queue": queue,
    }

    compiled = compile_pipeline()

    if compiled is not None:
        try:
            final_state = await compiled.ainvoke(initial_state)
        except Exception as exc:
            print(f"[Pipeline] LangGraph failed ({exc}), fallback")
            traceback.print_exc()
            final_state = await _run_sequential(initial_state)
    else:
        final_state = await _run_sequential(initial_state)

    # Fire message callback
    if on_message and final_state.get("stream_messages"):
        for msg in final_state["stream_messages"]:
            if asyncio.iscoroutinefunction(on_message):
                await on_message(msg)
            else:
                on_message(msg)

    # Cleanup queue
    if job_id:
        remove_message_queue(job_id)

    return final_state.get("report", {})
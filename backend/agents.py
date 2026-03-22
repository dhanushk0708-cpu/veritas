"""
VERITAS Agents — Groq-powered (with Gemini fallback if available).
PHASE 3: Enhanced AI media detection with reverse image search,
         improved error recovery, streaming-aware message queue.
"""

from __future__ import annotations

import asyncio
import base64
import json
import time
import traceback
from typing import Any, Optional

from config import (
    GEMINI_API_KEY,
    GROQ_API_KEY,
    TAVILY_API_KEY,
)
from tools import (
    extract_domain,
    score_source_authority,
    generate_text_diff,
    detect_temporal_markers,
    calculate_freshness_score,
    calculate_weighted_consensus,
)

# ═══════════════════════════════════════════════════════════════════════════════
# Provider Setup
# ═══════════════════════════════════════════════════════════════════════════════

_groq_client = None
_gemini_client = None
LLM_PROVIDER = "none"

GROQ_MODEL_LARGE = "llama-3.3-70b-versatile"
GROQ_MODEL_FAST = "llama-3.1-8b-instant"
GROQ_MODEL_VISION = "llama-3.2-11b-vision-preview"

if GROQ_API_KEY:
    try:
        from groq import Groq
        _groq_client = Groq(api_key=GROQ_API_KEY)
        LLM_PROVIDER = "groq"
        print(f"  [AGENTS] Using Groq API (model: {GROQ_MODEL_LARGE})")
    except Exception as e:
        print(f"  [AGENTS] Groq init failed: {e}")

if LLM_PROVIDER == "none" and GEMINI_API_KEY:
    try:
        from google import genai
        from google.genai import types as gtypes
        _gemini_client = genai.Client(api_key=GEMINI_API_KEY)
        LLM_PROVIDER = "gemini"
        print(f"  [AGENTS] Using Gemini API")
    except Exception as e:
        print(f"  [AGENTS] Gemini init failed: {e}")

if LLM_PROVIDER == "none":
    print("  [AGENTS] ERROR: No LLM provider available! Set GROQ_API_KEY in .env")

_groq_semaphore = asyncio.Semaphore(3)
_last_groq_call = 0.0
GROQ_DELAY = 2.5


# ═══════════════════════════════════════════════════════════════════════════════
# Rate Limiter
# ═══════════════════════════════════════════════════════════════════════════════

async def _groq_rate_limit():
    global _last_groq_call
    now = time.time()
    elapsed = now - _last_groq_call
    if elapsed < GROQ_DELAY:
        await asyncio.sleep(GROQ_DELAY - elapsed)
    _last_groq_call = time.time()


# ═══════════════════════════════════════════════════════════════════════════════
# Core LLM Calls
# ═══════════════════════════════════════════════════════════════════════════════

async def _call_llm_json(prompt: str, use_fast_model: bool = False, retries: int = 3) -> Any:
    if LLM_PROVIDER == "groq" and _groq_client:
        return await _call_groq_json(prompt, use_fast_model, retries)
    elif LLM_PROVIDER == "gemini" and _gemini_client:
        return await _call_gemini_json(prompt, retries)
    else:
        raise RuntimeError("No LLM provider configured. Set GROQ_API_KEY in .env")


async def _call_llm_text(prompt: str, use_fast_model: bool = False, retries: int = 3) -> str:
    if LLM_PROVIDER == "groq" and _groq_client:
        return await _call_groq_text(prompt, use_fast_model, retries)
    elif LLM_PROVIDER == "gemini" and _gemini_client:
        return await _call_gemini_text(prompt, retries)
    else:
        raise RuntimeError("No LLM provider configured. Set GROQ_API_KEY in .env")


# ═══════════════════════════════════════════════════════════════════════════════
# Groq Implementation
# ═══════════════════════════════════════════════════════════════════════════════

async def _call_groq_json(prompt: str, use_fast_model: bool = False, retries: int = 3) -> Any:
    model = GROQ_MODEL_FAST if use_fast_model else GROQ_MODEL_LARGE
    last_exc = None
    if "json" not in prompt.lower():
        prompt += "\n\nReturn your response as valid JSON."
    for attempt in range(retries):
        try:
            async with _groq_semaphore:
                await _groq_rate_limit()
                response = await asyncio.to_thread(
                    _groq_client.chat.completions.create,
                    model=model,
                    messages=[
                        {"role": "system", "content": "You are a precise AI. Always return valid JSON only. No markdown fences."},
                        {"role": "user", "content": prompt}
                    ],
                    response_format={"type": "json_object"},
                    temperature=0.2,
                    max_tokens=4096,
                )
            text = response.choices[0].message.content.strip()
            if text.startswith("```"):
                lines = text.split("\n")
                lines = [l for l in lines if not l.strip().startswith("```")]
                text = "\n".join(lines).strip()
            return json.loads(text)
        except json.JSONDecodeError as exc:
            last_exc = exc
            if attempt < retries - 1:
                prompt += "\n\nCRITICAL: Return ONLY valid JSON."
                await asyncio.sleep(2 ** attempt)
        except Exception as exc:
            last_exc = exc
            if "rate_limit" in str(exc).lower() or "429" in str(exc):
                wait = 10 * (attempt + 1)
                print(f"[Groq] Rate limited, waiting {wait}s...")
                await asyncio.sleep(wait)
            elif attempt < retries - 1:
                await asyncio.sleep(2 ** attempt)
    raise RuntimeError(f"Groq JSON failed after {retries} tries: {last_exc}")


async def _call_groq_text(prompt: str, use_fast_model: bool = False, retries: int = 3) -> str:
    model = GROQ_MODEL_FAST if use_fast_model else GROQ_MODEL_LARGE
    last_exc = None
    for attempt in range(retries):
        try:
            async with _groq_semaphore:
                await _groq_rate_limit()
                response = await asyncio.to_thread(
                    _groq_client.chat.completions.create,
                    model=model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.3,
                    max_tokens=2048,
                )
            return response.choices[0].message.content.strip()
        except Exception as exc:
            last_exc = exc
            if "rate_limit" in str(exc).lower() or "429" in str(exc):
                wait = 10 * (attempt + 1)
                print(f"[Groq] Rate limited, waiting {wait}s...")
                await asyncio.sleep(wait)
            elif attempt < retries - 1:
                await asyncio.sleep(2 ** attempt)
    raise RuntimeError(f"Groq text failed after {retries} tries: {last_exc}")


async def _call_groq_vision(prompt: str, image_bytes: bytes, retries: int = 3) -> dict:
    b64_image = base64.b64encode(image_bytes).decode("utf-8")
    last_exc = None
    for attempt in range(retries):
        try:
            async with _groq_semaphore:
                await _groq_rate_limit()
                response = await asyncio.to_thread(
                    _groq_client.chat.completions.create,
                    model=GROQ_MODEL_VISION,
                    messages=[{
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt + "\n\nReturn valid JSON."},
                            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_image}"}},
                        ],
                    }],
                    response_format={"type": "json_object"},
                    temperature=0.2,
                    max_tokens=2048,
                )
            text = response.choices[0].message.content.strip()
            return json.loads(text)
        except Exception as exc:
            last_exc = exc
            if "rate_limit" in str(exc).lower():
                await asyncio.sleep(10 * (attempt + 1))
            elif attempt < retries - 1:
                await asyncio.sleep(2 ** attempt)
    raise RuntimeError(f"Groq vision failed: {last_exc}")


# ═══════════════════════════════════════════════════════════════════════════════
# Gemini Implementation (fallback only)
# ═══════════════════════════════════════════════════════════════════════════════

async def _call_gemini_json(prompt: str, retries: int = 3) -> Any:
    from google.genai import types as gt
    last_exc = None
    for attempt in range(retries):
        try:
            response = await asyncio.to_thread(
                _gemini_client.models.generate_content,
                model="gemini-2.0-flash", contents=prompt,
                config=gt.GenerateContentConfig(response_mime_type="application/json", temperature=0.2),
            )
            text = response.text.strip()
            if text.startswith("```"):
                lines = [l for l in text.split("\n") if not l.strip().startswith("```")]
                text = "\n".join(lines).strip()
            return json.loads(text)
        except Exception as exc:
            last_exc = exc
            if attempt < retries - 1:
                await asyncio.sleep(2 ** attempt)
    raise RuntimeError(f"Gemini JSON failed: {last_exc}")


async def _call_gemini_text(prompt: str, retries: int = 3) -> str:
    from google.genai import types as gt
    last_exc = None
    for attempt in range(retries):
        try:
            response = await asyncio.to_thread(
                _gemini_client.models.generate_content,
                model="gemini-2.0-flash", contents=prompt,
                config=gt.GenerateContentConfig(temperature=0.3),
            )
            return response.text.strip()
        except Exception as exc:
            last_exc = exc
            if attempt < retries - 1:
                await asyncio.sleep(2 ** attempt)
    raise RuntimeError(f"Gemini text failed: {last_exc}")


_call_gemini_json_compat = _call_llm_json


# ═══════════════════════════════════════════════════════════════════════════════
# AGENT 1: Claim Extraction (Phase 2 Enhanced)
# ═══════════════════════════════════════════════════════════════════════════════

async def extract_claims(text: str) -> list[dict]:
    prompt = f"""You are an expert fact-checker and logical analyst. Your task is to extract every verifiable factual statement from the text below and map logical dependencies between claims.

Think step by step:
1. First, read the ENTIRE text carefully.
2. Identify each sentence or clause that makes a factual assertion that can be independently verified against external sources.
3. Skip opinions, questions, subjective value judgments, and rhetorical statements.
4. Break compound factual statements into atomic claims (one fact per claim).
5. For each claim, determine its category:
   - "factual": A straightforward fact (e.g., "Company X was founded in 2010")
   - "statistical": Involves numbers, percentages, metrics (e.g., "Revenue grew 40%")
   - "temporal": References time-sensitive information (e.g., "The CEO is John Smith")
   - "comparative": Compares entities using superlatives or rankings (e.g., "The largest company")
6. For each claim, identify which OTHER claims it LOGICALLY DEPENDS ON.
7. For each claim, determine if it is TIME-SENSITIVE.

TEXT TO ANALYZE:
\"\"\"
{text[:5000]}
\"\"\"

Return JSON with key "claims" — an array of claim objects:
{{
  "claims": [
    {{
      "id": 1,
      "text": "<exact verifiable claim text>",
      "category": "<factual|statistical|temporal|comparative>",
      "depends_on": [],
      "is_temporal": false,
      "temporal_context": null
    }}
  ]
}}

Extract between 1 and 15 claims maximum."""

    try:
        data = await _call_llm_json(prompt)
        items = data.get("claims", data) if isinstance(data, dict) else data if isinstance(data, list) else []
        claims = []
        seen_ids: set[int] = set()
        for i, item in enumerate(items):
            claim_id = item.get("id", i + 1)
            while claim_id in seen_ids:
                claim_id += 100
            seen_ids.add(claim_id)
            raw_deps = item.get("depends_on", [])
            valid_deps = [d for d in raw_deps if isinstance(d, int)]
            claim_text = str(item.get("text", ""))
            temporal_markers = detect_temporal_markers(claim_text)
            is_temporal_from_text = temporal_markers.get("is_temporal", False)
            is_temporal_from_llm = bool(item.get("is_temporal", False))
            temporal_context = item.get("temporal_context")
            if not temporal_context and is_temporal_from_text:
                markers = temporal_markers.get("markers_found", [])
                if markers:
                    temporal_context = markers[0].get("text", None)
            claim = {
                "id": claim_id, "text": claim_text,
                "category": item.get("category", "factual"),
                "depends_on": valid_deps,
                "is_temporal": is_temporal_from_llm or is_temporal_from_text,
                "temporal_context": temporal_context,
            }
            if claim["text"]:
                claims.append(claim)

        all_ids = {c["id"] for c in claims}
        for claim in claims:
            claim["depends_on"] = [d for d in claim["depends_on"] if d in all_ids and d != claim["id"]]
        return claims
    except Exception as exc:
        print(f"[extract_claims] Error: {exc}")
        traceback.print_exc()
        import re
        sentences = re.split(r"(?<=[.!?])\s+", text.strip())
        return [
            {"id": i + 1, "text": s.strip(), "category": "factual",
             "depends_on": [], "is_temporal": False, "temporal_context": None}
            for i, s in enumerate(sentences)
            if len(s.strip()) > 15 and not s.strip().endswith("?")
        ][:15]


# ═══════════════════════════════════════════════════════════════════════════════
# AGENT 2: Search Query Generation
# ═══════════════════════════════════════════════════════════════════════════════

async def generate_search_queries(claim: str) -> list[str]:
    prompt = f"""Generate 3 diverse search queries to verify or refute this claim:
"{claim}"

1. A DIRECT factual query
2. An AUTHORITATIVE source query (add "official report", "government data", etc.)
3. A COUNTER-EVIDENCE query (add "fact check", "debunked", etc.)

Return JSON: {{"queries": ["query1", "query2", "query3"]}}"""

    try:
        data = await _call_llm_json(prompt, use_fast_model=True)
        queries = data.get("queries", data if isinstance(data, list) else [claim])
        return [str(q) for q in queries[:3]]
    except Exception:
        return [claim, f"{claim} official data", f"{claim} fact check"]


# ═══════════════════════════════════════════════════════════════════════════════
# AGENT 3: Claim Verification with Enhanced Bayesian Updating
# ═══════════════════════════════════════════════════════════════════════════════

async def verify_claim_with_evidence(claim: str, sources: list[dict]) -> dict:
    if not sources:
        return {
            "verdict": "UNVERIFIABLE", "confidence": 0.5,
            "bayesian_trail": [], "sources": [],
            "gemini_reasoning": "No sources found to verify this claim.",
            "consensus": {
                "support_pct": 0, "contradict_pct": 0, "neutral_pct": 100,
                "consensus_level": "No sources", "weighted_support": 0,
                "weighted_contradict": 0, "independent_sources_used": 0,
            },
        }

    source_descs = []
    for idx, src in enumerate(sources):
        content = src.get("content", "") or src.get("raw_content", "")
        content = content[:800]
        source_descs.append(
            f"SOURCE {idx}:\n  Title: {src.get('title', 'Unknown')}\n"
            f"  URL: {src.get('url', 'Unknown')}\n  Content: {content}"
        )
    sources_text = "\n\n".join(source_descs)

    prompt = f"""You are an expert fact-checker performing rigorous evidence analysis.

CLAIM TO VERIFY: "{claim}"

EVIDENCE SOURCES:
{sources_text}

For EACH source determine:
a) STANCE: SUPPORT, CONTRADICT, or NEUTRAL
b) STRENGTH: strong, moderate, weak
c) RELEVANT_EXCERPT: specific text
d) REASONING: 1-2 sentences

IMPORTANT: Different numbers = CONTRADICTION.

Return JSON:
{{
  "source_analyses": [
    {{"source_index": 0, "source_url": "...", "stance": "supports", "strength": "strong", "relevant_excerpt": "...", "reasoning": "..."}}
  ],
  "initial_assessment": "TRUE",
  "reasoning": "overall explanation"
}}"""

    try:
        result = await _call_llm_json(prompt)
    except Exception as exc:
        return {
            "verdict": "UNVERIFIABLE", "confidence": 0.5,
            "bayesian_trail": [], "sources": [],
            "gemini_reasoning": f"LLM analysis failed: {exc}",
            "consensus": {
                "support_pct": 0, "contradict_pct": 0, "neutral_pct": 100,
                "consensus_level": "Analysis failed", "weighted_support": 0,
                "weighted_contradict": 0, "independent_sources_used": 0,
            },
        }

    bayesian_trail = []
    source_evidences = []
    confidence = 0.5

    for analysis in result.get("source_analyses", []):
        src_idx = analysis.get("source_index", 0)
        src_url = analysis.get("source_url", "")
        original = sources[src_idx] if 0 <= src_idx < len(sources) else {}
        src_url = original.get("url", src_url)
        domain = extract_domain(src_url)
        authority = score_source_authority(src_url)
        raw_stance = analysis.get("stance", "neutral").lower().strip()
        # Normalize stance values (LLM may return "support" or "supports", etc.)
        if raw_stance in ("support", "supports", "supporting", "confirm", "confirms", "true"):
            stance = "supports"
        elif raw_stance in ("contradict", "contradicts", "contradicting", "refute", "refutes", "deny", "denies", "false"):
            stance = "contradicts"
        else:
            stance = "neutral"
        strength = analysis.get("strength", "moderate").lower()
        strength_multiplier = {"strong": 1.0, "moderate": 0.6, "weak": 0.3}.get(strength, 0.5)
        effective_authority = authority * strength_multiplier
        prior = confidence
        if stance == "supports":
            confidence = confidence + (1 - confidence) * effective_authority * 0.4
        elif stance == "contradicts":
            confidence = confidence - confidence * effective_authority * 0.4
        confidence = max(0.01, min(0.99, confidence))
        bayesian_trail.append({
            "source": domain or src_url[:40], "authority": round(authority, 2),
            "stance": stance, "strength": strength,
            "effective_authority": round(effective_authority, 2),
            "prior": round(prior, 4), "posterior": round(confidence, 4),
        })
        source_evidences.append({
            "url": src_url, "domain": domain, "title": original.get("title", ""),
            "snippet": analysis.get("relevant_excerpt", "")[:500],
            "authority_score": round(authority, 2), "stance": stance,
            "strength": strength, "is_independent": True,
        })

    if confidence > 0.80:
        verdict = "TRUE"
    elif confidence >= 0.60:
        verdict = "PARTIALLY TRUE"
    elif confidence >= 0.40:
        verdict = "UNVERIFIABLE"
    else:
        verdict = "FALSE"

    consensus = calculate_weighted_consensus(source_evidences)

    return {
        "verdict": verdict, "confidence": round(confidence, 4),
        "bayesian_trail": bayesian_trail, "sources": source_evidences,
        "gemini_reasoning": result.get("reasoning", ""),
        "consensus": consensus,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# AGENT 4: Claim Surgery (Phase 2 Enhanced)
# ═══════════════════════════════════════════════════════════════════════════════

async def generate_claim_surgery(claim: str, evidence: list[dict], verdict: str) -> dict:
    evidence_summary = "\n".join(
        f"- [{e.get('domain', 'source')}] (authority: {e.get('authority_score', 0.35):.2f}, stance: {e.get('stance', 'unknown')}): "
        f"{e.get('snippet', '')[:300]}"
        for e in evidence[:8]
    )
    prompt = f"""You are a precision fact-checker performing "claim surgery".

This claim has been verified as **{verdict}**:

ORIGINAL CLAIM: "{claim}"

EVIDENCE FOUND:
{evidence_summary}

Generate:
1. CORRECTED version (keep close to original, change only inaccurate parts)
2. DIFF showing what changed
3. DISTORTION SCORES (0-10 each): exaggeration, context_removal, cherry_picking, emotional_manipulation

Return JSON:
{{
  "original": "<original>",
  "corrected": "<corrected>",
  "what_is_wrong": "<specific error>",
  "diff": [{{"type": "unchanged", "text": "..."}}, {{"type": "removed", "text": "..."}}, {{"type": "added", "text": "..."}}],
  "exaggeration_score": 0.0,
  "context_removal_score": 0.0,
  "cherry_picking_score": 0.0,
  "emotional_manipulation_score": 0.0
}}"""

    try:
        data = await _call_llm_json(prompt)
        original = data.get("original", claim)
        corrected = data.get("corrected", claim)
        diff_from_llm = data.get("diff", [])
        if not diff_from_llm or len(diff_from_llm) < 2:
            diff_from_llm = generate_text_diff(original, corrected)
        validated_diff = []
        for segment in diff_from_llm:
            if isinstance(segment, dict) and "type" in segment and "text" in segment:
                if segment["type"] in ("unchanged", "removed", "added"):
                    validated_diff.append(segment)
        if not validated_diff:
            validated_diff = generate_text_diff(original, corrected)
        return {
            "original": original, "corrected": corrected,
            "what_is_wrong": data.get("what_is_wrong", ""),
            "diff": validated_diff,
            "exaggeration_score": float(data.get("exaggeration_score", 0)),
            "context_removal_score": float(data.get("context_removal_score", 0)),
            "cherry_picking_score": float(data.get("cherry_picking_score", 0)),
            "emotional_manipulation_score": float(data.get("emotional_manipulation_score", 0)),
        }
    except Exception as exc:
        print(f"[claim_surgery] Error: {exc}")
        basic_diff = generate_text_diff(claim, claim)
        return {
            "original": claim, "corrected": claim,
            "what_is_wrong": f"Surgery generation failed: {exc}",
            "diff": basic_diff,
            "exaggeration_score": 0, "context_removal_score": 0,
            "cherry_picking_score": 0, "emotional_manipulation_score": 0,
        }


# ═══════════════════════════════════════════════════════════════════════════════
# AGENT 5: Cognitive Bias Detection (Phase 2 Enhanced)
# ═══════════════════════════════════════════════════════════════════════════════

async def detect_cognitive_biases(text: str) -> list[dict]:
    prompt = f"""You are a cognitive psychology expert specializing in media manipulation analysis.

TEXT TO ANALYZE:
\"\"\"
{text[:4000]}
\"\"\"

Check for these 8 techniques:
1. Anchoring Bias — extreme opening numbers
2. Bandwagon Effect — "everyone agrees"
3. Appeal to Authority — unnamed experts
4. Cherry Picking — one-sided data
5. False Dichotomy — only two options
6. Weasel Words — vague attributions
7. Emotional Appeal — fear/hope/anger language
8. Confirmation Bias Exploitation — tells readers what they already believe

ONLY flag what you can point to with exact text evidence.

Return JSON:
{{
  "biases": [{{"bias_type": "...", "score": 0, "excerpt": "...", "explanation": "..."}}],
  "overall_manipulation_level": "none|low|moderate|high|extreme",
  "manipulation_summary": "..."
}}"""

    try:
        data = await _call_llm_json(prompt)
        biases_raw = data.get("biases", data if isinstance(data, list) else [])
        biases = []
        for b in biases_raw:
            if not b.get("bias_type"):
                continue
            biases.append({
                "bias_type": str(b.get("bias_type", "")),
                "score": float(b.get("score", 0)),
                "excerpt": str(b.get("excerpt", "")),
                "explanation": str(b.get("explanation", "")),
            })
        return biases
    except Exception as exc:
        print(f"[detect_cognitive_biases] Error: {exc}")
        return []


# ═══════════════════════════════════════════════════════════════════════════════
# AGENT 6: Temporal Analysis (Phase 2 Enhanced)
# ═══════════════════════════════════════════════════════════════════════════════

async def analyze_temporal_sensitivity(claim: str) -> dict:
    markers = detect_temporal_markers(claim)
    prompt = f"""Analyze this claim for time-sensitivity.

CLAIM: "{claim}"

DETECTED MARKERS: explicit dates: {markers.get('has_explicit_date', False)}, implicit time: {markers.get('has_implicit_time', False)}, roles: {markers.get('has_roles', False)}, records: {markers.get('has_records', False)}

Return JSON:
{{
  "is_temporal": true,
  "temporal_references": ["..."],
  "truth_half_life": "...",
  "truth_timeline": [{{"period": "...", "status": "TRUE"}}],
  "freshness_warning": "warning or null",
  "domain": "category",
  "expiration_risk": "low|medium|high"
}}"""

    try:
        data = await _call_llm_json(prompt, use_fast_model=True)
        is_temporal = bool(data.get("is_temporal", False)) or markers.get("is_temporal", False)
        temporal_refs = data.get("temporal_references", [])
        if not temporal_refs and markers.get("markers_found"):
            temporal_refs = [m.get("text", "") for m in markers["markers_found"] if m.get("text")]
        freshness_score = 0.5
        if temporal_refs:
            combined_refs = " ".join(str(r) for r in temporal_refs)
            freshness_score = calculate_freshness_score(combined_refs)
        truth_timeline = data.get("truth_timeline", [])
        if not truth_timeline and is_temporal:
            truth_timeline = [{"period": "Current", "status": "NEEDS VERIFICATION"}]
        return {
            "is_temporal": is_temporal, "temporal_references": temporal_refs,
            "truth_half_life": data.get("truth_half_life", markers.get("estimated_half_life", "unknown")),
            "truth_timeline": truth_timeline,
            "freshness_warning": data.get("freshness_warning"),
            "freshness_score": freshness_score,
            "domain": data.get("domain", markers.get("category", "default")),
            "expiration_risk": data.get("expiration_risk", "medium" if is_temporal else "low"),
            "static_markers": markers,
        }
    except Exception as exc:
        print(f"[analyze_temporal_sensitivity] Error: {exc}")
        return {
            "is_temporal": markers.get("is_temporal", False),
            "temporal_references": [m.get("text", "") for m in markers.get("markers_found", [])],
            "truth_half_life": markers.get("estimated_half_life", "unknown"),
            "truth_timeline": [], "freshness_warning": None,
            "freshness_score": 0.5,
            "domain": markers.get("category", "default"),
            "expiration_risk": "unknown", "static_markers": markers,
        }


# ═══════════════════════════════════════════════════════════════════════════════
# AGENT 7: AI Text Detection (LLM Analysis)
# ═══════════════════════════════════════════════════════════════════════════════

async def detect_ai_text_llm(text: str) -> dict:
    prompt = f"""You are an AI text detection expert. Analyze this text.

TEXT:
\"\"\"
{text[:3000]}
\"\"\"

Check: smooth flow, formulaic structure, generic examples, transition overuse, hedging, lack of personality.

Return JSON:
{{
  "ai_probability": 50,
  "reasoning": "...",
  "model_guess": "unknown",
  "suspicious_passages": [],
  "signals_found": [],
  "confidence": "medium"
}}"""

    try:
        data = await _call_llm_json(prompt)
        return {
            "ai_probability": int(data.get("ai_probability", 50)),
            "reasoning": str(data.get("reasoning", "")),
            "model_guess": str(data.get("model_guess", "unknown")),
            "suspicious_passages": data.get("suspicious_passages", []),
            "signals_found": data.get("signals_found", []),
            "confidence": data.get("confidence", "medium"),
        }
    except Exception as exc:
        return {
            "ai_probability": 50, "reasoning": f"Analysis failed: {exc}",
            "model_guess": "unknown", "suspicious_passages": [],
            "signals_found": [], "confidence": "low",
        }


# ═══════════════════════════════════════════════════════════════════════════════
# AGENT 8: Image AI Detection (PHASE 3 — with reverse image search)
# ═══════════════════════════════════════════════════════════════════════════════

async def analyze_image_for_ai(image_url: str, metadata: dict) -> dict:
    """
    Full image forensics: EXIF metadata + Vision AI analysis + Reverse image search.
    Phase 3: Added reverse image search integration.
    """
    from tools import reverse_image_search, download_image_bytes

    result = {
        "image_url": image_url,
        "ai_probability": 0,
        "metadata_flags": metadata.get("flags", []),
        "visual_artifacts": [],
        "reverse_search_result": "Not checked",
        "reverse_search_details": {},
        "verdict": "UNKNOWN",
        "confidence": 0.0,
    }

    # ── Step 1: Metadata scoring ─────────────────────────────────────────
    metadata_score = 0
    if not metadata.get("has_exif"):
        metadata_score += 30
    if not metadata.get("camera"):
        metadata_score += 10
    if any("AI tool" in f for f in metadata.get("flags", [])):
        metadata_score = 95
    if any("Date inconsistency" in f for f in metadata.get("flags", [])):
        metadata_score += 10

    # ── Step 2: Vision analysis ──────────────────────────────────────────
    vision_score = 50  # default
    try:
        image_bytes = await download_image_bytes(image_url)

        if image_bytes and LLM_PROVIDER == "groq" and _groq_client:
            vision_prompt = """Analyze this image for signs of AI generation or manipulation.

Check for:
1. Unnatural skin texture or smoothness
2. Inconsistent lighting and shadows
3. Warped or nonsensical text in background
4. Hand/finger anomalies (wrong number, strange positions)
5. Inconsistent reflections in eyes or glasses
6. Background element inconsistencies
7. Unnatural symmetry
8. Edge artifacts or blending issues

Return JSON:
{"ai_probability": 0-100, "artifacts_found": [], "reasoning": "...", "confidence": 0.5}"""

            vision_data = await _call_groq_vision(vision_prompt, image_bytes)
            vision_score = int(vision_data.get("ai_probability", 50))
            result["visual_artifacts"] = vision_data.get("artifacts_found", [])
            result["confidence"] = float(vision_data.get("confidence", 0.5))
        elif image_bytes:
            # No vision model available — use metadata only
            vision_score = 50
            result["visual_artifacts"] = ["Vision analysis not available (no vision model)"]
    except Exception as exc:
        result["visual_artifacts"] = [f"Vision analysis error: {str(exc)[:100]}"]

    # ── Step 3: Reverse image search (Phase 3) ───────────────────────────
    try:
        reverse_result = await reverse_image_search(image_url)
        result["reverse_search_result"] = reverse_result.get("verdict", "Not checked")
        result["reverse_search_details"] = reverse_result

        # Adjust score based on reverse search
        if reverse_result.get("on_stock_sites"):
            # Found on stock sites — lower AI probability
            metadata_score = max(0, metadata_score - 20)
            vision_score = max(0, vision_score - 15)
        elif not reverse_result.get("found_online") and reverse_result.get("search_method") != "failed":
            # Not found anywhere online — increase suspicion
            metadata_score += 10
    except Exception as exc:
        result["reverse_search_result"] = f"Reverse search failed: {str(exc)[:60]}"

    # ── Step 4: Combine scores ───────────────────────────────────────────
    if metadata_score >= 95:
        final = 95
    else:
        final = int(metadata_score * 0.35 + vision_score * 0.65)
    final = max(0, min(100, final))

    result["ai_probability"] = final
    result["verdict"] = (
        "LIKELY AI-GENERATED" if final > 75 else
        "POSSIBLY AI-GENERATED" if final > 50 else
        "POSSIBLY AUTHENTIC" if final > 25 else "LIKELY AUTHENTIC"
    )

    return result


# ═══════════════════════════════════════════════════════════════════════════════
# AGENT 9: Truth Shield
# ═══════════════════════════════════════════════════════════════════════════════

async def generate_truth_shield(report: dict) -> dict:
    verdicts_text = "\n".join(
        f"- [{v.get('verdict','?')}] (confidence: {v.get('confidence', 0):.0%}): "
        f"\"{v.get('claim',{}).get('text','')[:80]}\""
        for v in report.get("verdicts", [])
    )
    biases_text = ""
    for b in report.get("cognitive_biases", [])[:5]:
        biases_text += f"- {b.get('bias_type', '')}: {b.get('excerpt', '')[:60]}...\n"

    prompt = f"""Based on these fact-check results, generate a protection report.

RESULTS:
{verdicts_text}

BIASES:
{biases_text if biases_text else "None"}

Accuracy: {report.get('overall_accuracy_score', 0):.1f}%

Return JSON:
{{
  "risk_matrix": {{"financial": 0, "health": 0, "social": 0, "legal": 0, "emotional": 0, "overall": 0}},
  "do_list": ["5-7 SPECIFIC actions"],
  "dont_list": ["5-7 SPECIFIC avoidances"],
  "role_advice": {{"journalist": "...", "investor": "...", "student": "...", "general": "..."}},
  "vaccination_questions": ["4 critical questions SPECIFIC to this article"]
}}
Scores 0-10."""

    try:
        data = await _call_llm_json(prompt)
        risk = data.get("risk_matrix", {})
        return {
            "risk_matrix": {k: float(risk.get(k, 0)) for k in ["financial", "health", "social", "legal", "emotional", "overall"]},
            "do_list": data.get("do_list", []),
            "dont_list": data.get("dont_list", []),
            "role_advice": data.get("role_advice", {}),
            "vaccination_questions": data.get("vaccination_questions", []),
        }
    except Exception as exc:
        print(f"[generate_truth_shield] Error: {exc}")
        return {
            "risk_matrix": {"financial": 0, "health": 0, "social": 0, "legal": 0, "emotional": 0, "overall": 0},
            "do_list": ["Verify claims independently"],
            "dont_list": ["Don't share without verification"],
            "role_advice": {}, "vaccination_questions": ["Who benefits?"],
        }


# ═══════════════════════════════════════════════════════════════════════════════
# AGENT 10: Deep Autopsy (Phase 3 — with dated search for origin tracking)
# ═══════════════════════════════════════════════════════════════════════════════

# ═══════════════════════════════════════════════════════════════════════════════
# AGENT 10: Deep Autopsy (PHASE 4 — Full publisher forensics + copy network)
# ═══════════════════════════════════════════════════════════════════════════════

async def generate_deep_autopsy(url: str, false_claims: list[dict], all_sources: list[dict]) -> dict:
    """
    Full Deep Autopsy forensic investigation.
    Phase 4: Enhanced with scrape_publisher_profile, fetch_article_texts,
    build_copy_paste_network for comprehensive publisher + network analysis.
    """
    from tools import (
        whois_lookup, check_domain_impersonation, check_source_independence,
        search_tavily, search_tavily_dated, calculate_text_similarity,
        scrape_publisher_profile, fetch_article_texts, build_copy_paste_network,
    )

    domain = extract_domain(url) if url else ""
    publisher = None

    # ══════════════════════════════════════════════════════════════════════
    # SECTION A — Publisher Forensics (PHASE 4 ENHANCED)
    # ══════════════════════════════════════════════════════════════════════

    if domain:
        # Step 1: WHOIS data
        whois_data = await whois_lookup(domain)

        # Step 2: Domain impersonation check
        mimics = check_domain_impersonation(domain)

        # Step 3: Deep publisher profile scrape (PHASE 4 NEW)
        try:
            pub_profile = await scrape_publisher_profile(domain)
        except Exception as exc:
            print(f"[deep_autopsy] Publisher profile scrape failed: {exc}")
            pub_profile = {
                "has_about_page": False, "has_contact_page": False,
                "has_team_page": False, "about_page_content": "",
                "contact_info_found": [], "team_members_found": 0,
                "articles_estimated": 0, "articles_per_day": None,
                "has_author_bylines": False, "byline_ratio": 0.0,
                "ad_density_score": 0, "red_flags": [],
                "red_flag_severity": 0, "ssl_valid": False,
            }

        # Build red flags with severity weights
        red_flags: list[str] = []
        severity = 0

        # WHOIS flags
        age = whois_data.get("domain_age_days")
        if age is not None and age < 180:
            red_flags.append(f"Domain age < 6 months ({age} days)")
            severity += 15
        if whois_data.get("whois_hidden"):
            red_flags.append("WHOIS registration hidden")
            severity += 10

        # Impersonation flag
        if mimics:
            red_flags.append(f"Domain name mimics legitimate outlet: {mimics}")
            severity += 20

        # Publisher profile flags (PHASE 4)
        if not pub_profile.get("has_about_page"):
            red_flags.append("No about/about-us page found")
            severity += 10
        if not pub_profile.get("has_contact_page"):
            red_flags.append("No contact page found")
            severity += 10
        if not pub_profile.get("has_author_bylines"):
            red_flags.append("No author bylines found on articles")
            severity += 10

        apd = pub_profile.get("articles_per_day")
        if apd is not None and apd > 50:
            red_flags.append(f"Excessive article volume ({apd:.0f}/day) — possible content farm")
            severity += 15

        ad_score = pub_profile.get("ad_density_score", 0)
        if ad_score > 60:
            red_flags.append(f"Excessive ads/popups (ad density: {ad_score}/100)")
            severity += 5

        if not pub_profile.get("ssl_valid"):
            red_flags.append("SSL certificate invalid or missing")
            severity += 5

        # Add any red flags from publisher profile scrape
        for rf in pub_profile.get("red_flags", []):
            if rf not in red_flags:
                red_flags.append(rf)
                severity += pub_profile.get("red_flag_severity", 0) // max(1, len(pub_profile.get("red_flags", [1])))

        authority = score_source_authority(domain)
        if authority < 0.3:
            red_flags.append(f"Very low authority score ({authority:.2f})")
            severity += 10

        trust_score = max(0, 100 - severity)

        publisher = {
            "domain": domain,
            "trust_score": trust_score,
            "domain_age_days": age,
            "whois_hidden": whois_data.get("whois_hidden", False),
            "red_flags": red_flags,
            "classification": (
                "Trusted" if authority >= 0.8 else
                "Moderate" if authority >= 0.5 else
                "Low" if authority >= 0.3 else "Unreliable"
            ),
            "mimics_domain": mimics,
            "articles_per_day": apd,
            "registrar": whois_data.get("registrar"),
            "creation_date": whois_data.get("creation_date"),
            # Phase 4 additions
            "has_about_page": pub_profile.get("has_about_page", False),
            "has_contact_page": pub_profile.get("has_contact_page", False),
            "has_team_page": pub_profile.get("has_team_page", False),
            "team_members_found": pub_profile.get("team_members_found", 0),
            "has_author_bylines": pub_profile.get("has_author_bylines", False),
            "byline_ratio": pub_profile.get("byline_ratio", 0.0),
            "ad_density_score": ad_score,
            "articles_estimated": pub_profile.get("articles_estimated", 0),
            "contact_info_found": pub_profile.get("contact_info_found", []),
            "ssl_valid": pub_profile.get("ssl_valid", False),
            "about_page_snippet": pub_profile.get("about_page_content", "")[:300],
            "severity_total": severity,
        }

    # ══════════════════════════════════════════════════════════════════════
    # SECTION B — Claim Origin Tracking (dated search)
    # ══════════════════════════════════════════════════════════════════════

    origins = []
    for fc in false_claims[:3]:
        ct = fc.get("text", "")
        origin = {
            "claim_text": ct, "patient_zero_source": "Unknown",
            "patient_zero_date": "Unknown", "credibility": 0.0,
            "spread_timeline": [],
        }
        try:
            results = await search_tavily_dated(f'"{ct[:60]}"', max_results=5, days_back=90)
            if not results:
                results = await search_tavily(f'"{ct[:60]}"', max_results=5)
            if results:
                dated_results = [r for r in results if r.get("published_date")]
                if dated_results:
                    dated_results.sort(key=lambda r: r.get("published_date", ""))
                    patient_zero = dated_results[0]
                else:
                    patient_zero = results[0]
                origin["patient_zero_source"] = patient_zero.get("url", "")
                origin["patient_zero_date"] = patient_zero.get("published_date", "Unknown")
                origin["credibility"] = score_source_authority(patient_zero.get("url", ""))
                origin["spread_timeline"] = [
                    {
                        "source": r.get("url", ""),
                        "title": r.get("title", ""),
                        "date": r.get("published_date", "Unknown"),
                        "credibility": score_source_authority(r.get("url", "")),
                    }
                    for r in results
                ]
        except Exception:
            pass
        origins.append(origin)

    # ══════════════════════════════════════════════════════════════════════
    # SECTION C — Copy-Paste Network (PHASE 4 ENHANCED)
    # ══════════════════════════════════════════════════════════════════════

    # Collect unique URLs from all sources
    source_urls = list(set(
        s.get("url", "") for s in all_sources if s.get("url")
    ))[:10]

    # Fetch actual article texts for deep similarity analysis
    try:
        fetched_articles = await fetch_article_texts(source_urls, max_articles=8)
        copy_network = build_copy_paste_network(fetched_articles)
    except Exception as exc:
        print(f"[deep_autopsy] Copy network failed: {exc}")
        # Fallback to basic independence check
        independence = check_source_independence(all_sources)
        copy_network = {
            "articles": [{"url": s.get("url", ""), "title": s.get("title", "")} for s in all_sources[:10]],
            "similarity_pairs": independence.get("similarity_pairs", []),
            "independent_count": independence.get("independent_count", 0),
            "total_count": independence.get("total_count", 0),
            "amplification_ratio": independence.get("amplification_ratio", 1.0),
            "circular_reporting": independence.get("circular_reporting", False),
            "copy_chains": [],
        }

    # ══════════════════════════════════════════════════════════════════════
    # SECTION D — Related Misinformation Radar
    # ══════════════════════════════════════════════════════════════════════

    related = []
    if false_claims:
        try:
            topics = ", ".join(fc.get("text", "")[:50] for fc in false_claims[:2])
            data = await _call_llm_json(
                f"""Given these false/misleading claims: {topics}

What other misinformation might circulate about this topic?
Generate 3-5 related false claims that are commonly spread.

For each, also identify the ROOT CAUSE event that spawned this cluster of misinformation.

Return JSON:
{{
  "misinfo": [
    {{"claim": "the false claim", "danger_level": "low|medium|high", "reasoning": "why this is misinfo"}}
  ],
  "root_cause": "The original event or statement that spawned this misinformation cluster"
}}""",
                use_fast_model=True
            )
            related = data.get("misinfo", [])
            root_cause = data.get("root_cause", "")
            if root_cause:
                related.append({
                    "claim": f"[ROOT CAUSE]: {root_cause}",
                    "danger_level": "info",
                    "reasoning": "This is the original event that spawned the misinformation cluster",
                })
        except Exception:
            pass

    return {
        "publisher": publisher,
        "origins": origins,
        "copy_network": copy_network,
        "related_misinfo": related,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# AGENT 11: Debunk Arsenal
# ═══════════════════════════════════════════════════════════════════════════════

async def generate_debunk_arsenal(original_text: str, report: dict) -> dict:
    verdicts_text = "\n".join(
        f"[{v.get('verdict', '')}] {v.get('claim', {}).get('text', '')[:80]}"
        for v in report.get("verdicts", [])
    )
    corrections_text = ""
    for v in report.get("verdicts", []):
        surgery = v.get("surgery")
        if surgery and surgery.get("corrected"):
            corrections_text += f"- Original: {surgery.get('original', '')[:60]}\n"
            corrections_text += f"  Corrected: {surgery.get('corrected', '')[:60]}\n"

    prompt = f"""Create a complete debunking toolkit.

ARTICLE: {original_text[:2000]}

VERDICTS:
{verdicts_text}

CORRECTIONS:
{corrections_text if corrections_text else "No corrections yet"}

Return JSON:
{{
  "corrected_article": "<rewrite with errors fixed>",
  "changes_made": ["change1"],
  "twitter_thread": ["tweet1", "tweet2", "tweet3", "tweet4"],
  "whatsapp_forward": "<500 chars>",
  "linkedin_post": "<150 words>",
  "truth_card_data": {{"article_title": "...", "overall_verdict": "...", "true_count": 0, "false_count": 0, "partial_count": 0, "key_correction": "...", "verified_by": "VERITAS AI"}},
  "report_email_template": "<email>"
}}"""

    try:
        data = await _call_llm_json(prompt)
        verdicts = report.get("verdicts", [])
        true_count = sum(1 for v in verdicts if v.get("verdict") == "TRUE")
        false_count = sum(1 for v in verdicts if v.get("verdict") == "FALSE")
        partial_count = sum(1 for v in verdicts if v.get("verdict") == "PARTIALLY TRUE")
        truth_card = data.get("truth_card_data", {})
        truth_card["true_count"] = true_count
        truth_card["false_count"] = false_count
        truth_card["partial_count"] = partial_count
        truth_card["verified_by"] = "VERITAS AI"
        data["truth_card_data"] = truth_card
        return data
    except Exception as exc:
        print(f"[generate_debunk_arsenal] Error: {exc}")
        return {
            "corrected_article": original_text, "changes_made": [],
            "twitter_thread": [], "whatsapp_forward": "",
            "linkedin_post": "", "truth_card_data": {"verified_by": "VERITAS AI"},
            "report_email_template": "",
        }


# ═══════════════════════════════════════════════════════════════════════════════
# AGENTS 12-15: Voice, Translation, Language, Summary
# ═══════════════════════════════════════════════════════════════════════════════

async def generate_voice_narration(report: dict, language: str = "en") -> str:
    verdicts = report.get("verdicts", [])
    verdicts_text = "\n".join(
        f"- \"{v.get('claim', {}).get('text', '')[:60]}\" → {v.get('verdict', '?')} ({v.get('confidence', 0):.0%})"
        for v in verdicts
    )
    biases = report.get("cognitive_biases", [])
    bias_text = ""
    if biases:
        bias_text = "\nManipulation techniques found: " + ", ".join(b.get("bias_type", "") for b in biases[:3])
    lang_instruction = f"\nWrite in {language}." if language != "en" else ""
    prompt = f"""Write a 200-word detective-style narration. Be conversational.

RESULTS:
{verdicts_text}
{bias_text}

Accuracy: {report.get('overall_accuracy_score', 0):.1f}%
{lang_instruction}"""

    try:
        return await _call_llm_text(prompt, use_fast_model=True)
    except Exception:
        return f"Investigation complete. Accuracy: {report.get('overall_accuracy_score', 0):.1f}%."


async def translate_text(text: str, source_lang: str, target_lang: str) -> str:
    if source_lang == target_lang:
        return text
    try:
        return await _call_llm_text(
            f"Translate from {source_lang} to {target_lang}. Return ONLY translation:\n\n{text}",
            use_fast_model=True
        )
    except Exception:
        return text


async def detect_language(text: str) -> str:
    try:
        code = await _call_llm_text(
            f'What language? Return ONLY 2-letter ISO code:\n\n"{text[:300]}"',
            use_fast_model=True
        )
        code = code.strip().lower().replace('"', '').replace("'", "")[:5]
        import re as re_local
        match = re_local.search(r"\b([a-z]{2})\b", code)
        return match.group(1) if match else "en"
    except Exception:
        return "en"


async def generate_summary(report_data: dict) -> str:
    verdicts = report_data.get("verdicts", [])
    t = sum(1 for v in verdicts if v.get("verdict") == "TRUE")
    f = sum(1 for v in verdicts if v.get("verdict") == "FALSE")
    p = sum(1 for v in verdicts if v.get("verdict") == "PARTIALLY TRUE")
    u = sum(1 for v in verdicts if v.get("verdict") == "UNVERIFIABLE")
    score = report_data.get("overall_accuracy_score", 0)
    cascade_count = sum(1 for v in verdicts if v.get("cascade_warning"))
    prompt = (
        f"Write a concise 2-3 sentence fact-check summary. "
        f"{len(verdicts)} claims: {t} true, {f} false, {p} partial, {u} unverifiable. "
        f"Accuracy: {score:.1f}%."
    )
    if cascade_count:
        prompt += f" {cascade_count} cascade failures."
    if f > 0:
        false_texts = "; ".join(
            v.get("claim", {}).get("text", "")[:40]
            for v in verdicts if v.get("verdict") == "FALSE"
        )
        prompt += f" False claims: {false_texts}"
    prompt += " Be direct."
    try:
        return await _call_llm_text(prompt, use_fast_model=True)
    except Exception:
        return f"Verified {len(verdicts)} claims: {t} true, {f} false, {p} partial, {u} unverifiable. Accuracy: {score:.1f}%."


# ═══════════════════════════════════════════════════════════════════════════════
# AGENT 16: Self-Audit (Hallucination Honeypot)
# ═══════════════════════════════════════════════════════════════════════════════

async def run_self_audit(test_claims: list[dict]) -> list[dict]:
    audit_results = []
    for test in test_claims:
        test_name = test.get("test_name", "Unknown Test")
        test_claim = test.get("claim", "")
        expected_verdict = test.get("expected_verdict", "UNVERIFIABLE").upper()
        try:
            prompt = f"""You are a fact-checker. Verify this claim:
"{test_claim}"

Think step by step. Is this TRUE, FALSE, or UNVERIFIABLE?

Return JSON: {{"verdict": "TRUE or FALSE or UNVERIFIABLE", "confidence": 0.5, "reasoning": "brief explanation"}}"""

            result = await _call_llm_json(prompt, use_fast_model=True)
            actual_verdict = result.get("verdict", "UNVERIFIABLE").upper()
            actual_confidence = float(result.get("confidence", 0.5))
            reasoning = result.get("reasoning", "")
            passed = actual_verdict == expected_verdict
            if test_name == "Known True Fact":
                min_conf = test.get("expected_min_confidence", 0.7)
                if actual_confidence < min_conf:
                    passed = False
            elif test_name == "Known False Fact":
                if actual_verdict != "FALSE":
                    passed = False
            elif test_name == "Nonsense Claim":
                if actual_verdict not in ("UNVERIFIABLE", "FALSE"):
                    passed = False
            audit_results.append({
                "test_name": test_name, "input_claim": test_claim,
                "expected": expected_verdict, "actual": actual_verdict,
                "confidence": actual_confidence, "reasoning": reasoning,
                "passed": passed,
            })
        except Exception as exc:
            audit_results.append({
                "test_name": test_name, "input_claim": test_claim,
                "expected": expected_verdict, "actual": f"ERROR: {exc}",
                "confidence": 0.0, "reasoning": str(exc), "passed": False,
            })
    return audit_results


# ═══════════════════════════════════════════════════════════════════════════════
# AGENT 17: Combined AI Text Detection
# ═══════════════════════════════════════════════════════════════════════════════

async def detect_ai_text_combined(text: str, statistical_results: dict) -> dict:
    llm_result = await detect_ai_text_llm(text)
    statistical_score = statistical_results.get("total_statistical_score", 50)
    llm_score = llm_result.get("ai_probability", 50)
    final_score = int((statistical_score * 0.4) + (llm_score * 0.6))
    final_score = max(0, min(100, final_score))
    if final_score >= 80:
        verdict = "HIGHLY LIKELY AI-GENERATED"
    elif final_score >= 60:
        verdict = "LIKELY AI-GENERATED"
    elif final_score >= 40:
        verdict = "UNCERTAIN"
    elif final_score >= 20:
        verdict = "LIKELY HUMAN-WRITTEN"
    else:
        verdict = "HIGHLY LIKELY HUMAN-WRITTEN"

    signals_found = []
    if statistical_results.get("sentence_length_score", 0) >= 20:
        signals_found.append("Low sentence length variance (AI-like uniformity)")
    if statistical_results.get("ttr_score", 0) >= 15:
        signals_found.append("Type-token ratio in AI-typical range")
    if statistical_results.get("paragraph_score", 0) >= 10:
        signals_found.append("Uniform paragraph lengths")
    if statistical_results.get("transition_score", 0) >= 10:
        signals_found.append("High transition word density")
    if statistical_results.get("hedge_score", 0) >= 8:
        signals_found.append("High hedge word density")
    signals_found.extend(llm_result.get("signals_found", []))

    return {
        "overall_score": final_score, "verdict": verdict,
        "statistical_signals": {
            "sentence_length_variance": statistical_results.get("sentence_length_variance", 0),
            "sentence_length_score": statistical_results.get("sentence_length_score", 0),
            "type_token_ratio": statistical_results.get("type_token_ratio", 0),
            "ttr_score": statistical_results.get("ttr_score", 0),
            "paragraph_length_uniformity": statistical_results.get("paragraph_length_uniformity", 0),
            "paragraph_score": statistical_results.get("paragraph_score", 0),
            "transition_word_density": statistical_results.get("transition_word_density", 0),
            "transition_score": statistical_results.get("transition_score", 0),
            "hedge_word_density": statistical_results.get("hedge_word_density", 0),
            "hedge_score": statistical_results.get("hedge_score", 0),
            "total_statistical_score": statistical_score,
        },
        "llm_analysis": {
            "ai_probability": llm_score,
            "reasoning": llm_result.get("reasoning", ""),
            "model_guess": llm_result.get("model_guess", "unknown"),
            "confidence": llm_result.get("confidence", "medium"),
        },
        "per_paragraph_scores": statistical_results.get("per_paragraph_stats", []),
        "likely_model": llm_result.get("model_guess", "unknown"),
        "suspicious_passages": llm_result.get("suspicious_passages", []),
        "signals_found": signals_found,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# AGENT 18: Quick Claim Verification
# ═══════════════════════════════════════════════════════════════════════════════

async def quick_verify_claim(claim: str) -> dict:
    prompt = f"""Verify this claim based on your knowledge:

CLAIM: "{claim}"

Return JSON:
{{"verdict": "TRUE or FALSE or PARTIALLY TRUE or UNVERIFIABLE", "confidence": 0.5, "reasoning": "...", "caveats": []}}"""

    try:
        result = await _call_llm_json(prompt, use_fast_model=True)
        return {
            "verdict": result.get("verdict", "UNVERIFIABLE").upper(),
            "confidence": float(result.get("confidence", 0.5)),
            "reasoning": result.get("reasoning", ""),
            "caveats": result.get("caveats", []),
        }
    except Exception as exc:
        return {"verdict": "UNVERIFIABLE", "confidence": 0.5,
                "reasoning": f"Failed: {exc}", "caveats": []}


# ═══════════════════════════════════════════════════════════════════════════════
# AGENT 19: Claim Cascade Analysis
# ═══════════════════════════════════════════════════════════════════════════════

def analyze_claim_cascade(claims: list[dict], verdicts: list[dict]) -> list[dict]:
    verdict_map = {}
    for v in verdicts:
        claim = v.get("claim", {})
        claim_id = claim.get("id")
        if claim_id is not None:
            verdict_map[claim_id] = v.get("verdict", "UNVERIFIABLE")

    updated_verdicts = []
    for v in verdicts:
        claim = v.get("claim", {})
        depends_on = claim.get("depends_on", [])
        cascade_warning = None
        false_dependencies = []
        for dep_id in depends_on:
            dep_verdict = verdict_map.get(dep_id)
            if dep_verdict in ("FALSE", "PARTIALLY TRUE"):
                false_dependencies.append(dep_id)
        if false_dependencies:
            cascade_warning = (
                f"CASCADE WARNING: This claim depends on claim(s) #{', #'.join(map(str, false_dependencies))} "
                f"which are FALSE or PARTIALLY TRUE. The context or validity of this claim may be compromised."
            )
        updated_verdict = dict(v)
        updated_verdict["cascade_warning"] = cascade_warning
        updated_verdicts.append(updated_verdict)
    return updated_verdicts


# ═══════════════════════════════════════════════════════════════════════════════
# AGENT 20: Evidence Quality Scorer
# ═══════════════════════════════════════════════════════════════════════════════

def calculate_evidence_quality_score(sources: list[dict]) -> dict:
    if not sources:
        return {
            "overall_quality": 0.0, "source_count": 0,
            "independent_count": 0, "tier_distribution": {},
            "stance_distribution": {}, "quality_grade": "F",
        }
    tier_counts = {"tier1": 0, "tier2": 0, "tier3": 0, "tier4": 0, "tier5": 0}
    stance_counts = {"supports": 0, "contradicts": 0, "neutral": 0}
    authority_sum = 0.0
    independent_count = sum(1 for s in sources if s.get("is_independent", True))

    for s in sources:
        authority = s.get("authority_score", 0.35)
        authority_sum += authority
        if authority >= 0.90:
            tier_counts["tier1"] += 1
        elif authority >= 0.70:
            tier_counts["tier2"] += 1
        elif authority >= 0.40:
            tier_counts["tier3"] += 1
        elif authority >= 0.10:
            tier_counts["tier4"] += 1
        else:
            tier_counts["tier5"] += 1
        stance = s.get("stance", "neutral").lower()
        if stance in stance_counts:
            stance_counts[stance] += 1

    avg_authority = authority_sum / len(sources)
    tier1_bonus = tier_counts["tier1"] * 15
    tier2_bonus = tier_counts["tier2"] * 10
    independence_ratio = independent_count / len(sources) if sources else 0
    overall_quality = min(100, (avg_authority * 60) + tier1_bonus + tier2_bonus + (independence_ratio * 20))

    if overall_quality >= 85:
        grade = "A"
    elif overall_quality >= 70:
        grade = "B"
    elif overall_quality >= 55:
        grade = "C"
    elif overall_quality >= 40:
        grade = "D"
    else:
        grade = "F"

    return {
        "overall_quality": round(overall_quality, 1),
        "source_count": len(sources),
        "independent_count": independent_count,
        "average_authority": round(avg_authority, 3),
        "tier_distribution": tier_counts,
        "stance_distribution": stance_counts,
        "quality_grade": grade,
    }

# ═══════════════════════════════════════════════════════════════════════════════
# PHASE 6: Enhanced Voice Narration — Detective Story
# ═══════════════════════════════════════════════════════════════════════════════

# (Replace the existing generate_voice_narration with this enhanced version)

async def generate_voice_narration(report: dict, language: str = "en") -> str:
    """
    Generate a detective-story narration from the verification results.
    Phase 6: Rich narrative with evidence details, source conflicts,
    and conversational detective tone. Multi-language support.
    """
    verdicts = report.get("verdicts", [])
    total = len(verdicts)
    true_count = sum(1 for v in verdicts if v.get("verdict") == "TRUE")
    false_count = sum(1 for v in verdicts if v.get("verdict") == "FALSE")
    partial_count = sum(1 for v in verdicts if v.get("verdict") == "PARTIALLY TRUE")
    score = report.get("overall_accuracy_score", 0)

    # Build detailed evidence summary
    evidence_details = []
    for v in verdicts[:5]:
        claim_text = v.get("claim", {}).get("text", "")[:60]
        verdict_str = v.get("verdict", "?")
        conf = v.get("confidence", 0)
        sources_found = len(v.get("sources", []))
        supporting = sum(1 for s in v.get("sources", []) if s.get("stance") == "supports")
        contradicting = sum(1 for s in v.get("sources", []) if s.get("stance") == "contradicts")

        detail = f'- "{claim_text}" → {verdict_str} ({conf:.0%} confidence, {sources_found} sources: {supporting} supporting, {contradicting} contradicting)'
        evidence_details.append(detail)

    evidence_text = "\n".join(evidence_details)

    # Bias info
    biases = report.get("cognitive_biases", [])
    bias_text = ""
    if biases:
        bias_names = ", ".join(b.get("bias_type", "") for b in biases[:3])
        bias_text = f"\nManipulation techniques detected: {bias_names}"

    # Cascade info
    cascade_count = sum(1 for v in verdicts if v.get("cascade_warning"))
    cascade_text = ""
    if cascade_count:
        cascade_text = f"\n{cascade_count} claim(s) collapsed like dominoes because they depended on false foundational claims."

    # AI detection info
    ai_det = report.get("ai_text_detection", {})
    ai_text = ""
    if ai_det.get("overall_score", 0) > 50:
        ai_text = f"\nInterestingly, the text itself shows a {ai_det['overall_score']}% probability of being AI-generated."

    # Language instruction
    lang_map = {
        "en": "English", "es": "Spanish", "hi": "Hindi", "fr": "French",
        "de": "German", "zh": "Chinese (Mandarin)", "ar": "Arabic",
        "ja": "Japanese", "pt": "Portuguese", "ko": "Korean",
        "ru": "Russian", "it": "Italian", "nl": "Dutch", "tr": "Turkish",
        "bn": "Bengali", "ta": "Tamil", "te": "Telugu", "ur": "Urdu",
    }
    lang_name = lang_map.get(language, language)
    lang_instruction = f"\n\nIMPORTANT: Write the ENTIRE narration in {lang_name}." if language != "en" else ""

    prompt = f"""Based on these verification results, write a 200-250 word narrative as if you're 
a detective explaining your investigation to a friend at a coffee shop.

STYLE RULES:
- Be conversational and engaging — NOT dry or academic
- Use detective metaphors: "I dug into...", "The trail led me to...", "Here's where it gets interesting..."
- Include specific details from the evidence
- Build tension — start with what you found, reveal the truth dramatically
- End with practical advice for the reader
- Use short sentences mixed with longer ones for rhythm

INVESTIGATION RESULTS:
Overall accuracy: {score:.1f}%
Claims analyzed: {total} ({true_count} true, {false_count} false, {partial_count} partial)

DETAILED FINDINGS:
{evidence_text}
{bias_text}
{cascade_text}
{ai_text}
{lang_instruction}"""

    try:
        return await _call_llm_text(prompt, use_fast_model=False)
    except Exception:
        fallback = (
            f"Investigation complete. I checked {total} claims and found {true_count} true, "
            f"{false_count} false, and {partial_count} partially true. "
            f"Overall accuracy: {score:.1f}%."
        )
        if language != "en":
            try:
                return await translate_text(fallback, "en", language)
            except Exception:
                pass
        return fallback


# ═══════════════════════════════════════════════════════════════════════════════
# PHASE 6: Language Name Lookup
# ═══════════════════════════════════════════════════════════════════════════════

async def get_language_name(code: str) -> str:
    """Convert ISO 639-1 language code to full language name."""
    lang_names = {
        "en": "English", "es": "Spanish", "hi": "Hindi", "fr": "French",
        "de": "German", "zh": "Chinese", "ar": "Arabic", "ja": "Japanese",
        "pt": "Portuguese", "ko": "Korean", "ru": "Russian", "it": "Italian",
        "nl": "Dutch", "tr": "Turkish", "pl": "Polish", "sv": "Swedish",
        "da": "Danish", "fi": "Finnish", "th": "Thai", "vi": "Vietnamese",
        "id": "Indonesian", "ms": "Malay", "bn": "Bengali", "ta": "Tamil",
        "te": "Telugu", "ur": "Urdu", "uk": "Ukrainian", "el": "Greek",
        "he": "Hebrew", "ro": "Romanian", "cs": "Czech", "hu": "Hungarian",
        "no": "Norwegian", "sk": "Slovak", "bg": "Bulgarian", "hr": "Croatian",
        "sr": "Serbian", "sl": "Slovenian", "lt": "Lithuanian", "lv": "Latvian",
        "et": "Estonian", "mr": "Marathi", "gu": "Gujarati", "kn": "Kannada",
        "ml": "Malayalam", "pa": "Punjabi", "si": "Sinhala", "my": "Burmese",
        "km": "Khmer", "lo": "Lao", "ka": "Georgian", "am": "Amharic",
        "sw": "Swahili", "zu": "Zulu", "af": "Afrikaans", "sq": "Albanian",
    }
    return lang_names.get(code.lower(), code)


# ═══════════════════════════════════════════════════════════════════════════════
# PHASE 6: Translate Entire Report
# ═══════════════════════════════════════════════════════════════════════════════

async def translate_report(report: dict, target_language: str) -> dict:
    """
    Translate key parts of a verification report to the target language.
    Translates: summary, verdict explanations, claim surgery corrections,
    bias explanations, and narration.
    """
    if target_language == "en":
        return {
            "language": "en",
            "summary": report.get("summary", ""),
            "verdicts": [
                {
                    "claim_text": v.get("claim", {}).get("text", ""),
                    "verdict": v.get("verdict", ""),
                    "confidence": v.get("confidence", 0),
                }
                for v in report.get("verdicts", [])
            ],
        }

    lang_name = await get_language_name(target_language)

    # Translate summary
    summary = report.get("summary", "")
    translated_summary = ""
    if summary:
        try:
            translated_summary = await translate_text(summary, "en", target_language)
        except Exception:
            translated_summary = summary

    # Translate each verdict's claim text and surgery correction
    translated_verdicts = []
    for v in report.get("verdicts", []):
        claim_text = v.get("claim", {}).get("text", "")
        translated_claim = claim_text
        translated_correction = None

        try:
            translated_claim = await translate_text(claim_text, "en", target_language)
        except Exception:
            pass

        surgery = v.get("surgery")
        if surgery and surgery.get("corrected"):
            try:
                translated_correction = await translate_text(
                    surgery["corrected"], "en", target_language
                )
            except Exception:
                translated_correction = surgery["corrected"]

        translated_verdicts.append({
            "claim_text_original": claim_text,
            "claim_text_translated": translated_claim,
            "verdict": v.get("verdict", ""),
            "confidence": v.get("confidence", 0),
            "correction_translated": translated_correction,
        })

    # Translate bias explanations
    translated_biases = []
    for b in report.get("cognitive_biases", []):
        translated_exp = b.get("explanation", "")
        try:
            translated_exp = await translate_text(
                b.get("explanation", ""), "en", target_language
            )
        except Exception:
            pass
        translated_biases.append({
            "bias_type": b.get("bias_type", ""),
            "score": b.get("score", 0),
            "explanation_translated": translated_exp,
        })

    return {
        "language": target_language,
        "language_name": lang_name,
        "summary": translated_summary,
        "verdicts": translated_verdicts,
        "biases": translated_biases,
        "overall_accuracy_score": report.get("overall_accuracy_score", 0),
    }
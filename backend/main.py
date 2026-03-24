"""
VERITAS API — FastAPI application with all routes + WebSocket streaming.
PHASE 6: Voice input/output, standalone translation/language detection endpoints,
         output language support in verification flow.
"""

from __future__ import annotations

import asyncio
import time
import traceback
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional

import agents
from config import GEMINI_API_KEY, GROQ_API_KEY, TAVILY_API_KEY
from media_processor import media_runtime_status
from models import InputRequest
from misinfo_radar import fetch_trending_claims
from pipeline import (
    run_verification_pipeline,
    get_message_queue,
    remove_message_queue,
)
from video_processor import youtube_runtime_status


# ═══════════════════════════════════════════════════════════════════════════════
# In-Memory Storage
# ═══════════════════════════════════════════════════════════════════════════════

reports_store: dict[str, dict] = {}


# ═══════════════════════════════════════════════════════════════════════════════
# Application Lifespan
# ═══════════════════════════════════════════════════════════════════════════════

@asynccontextmanager
async def lifespan(app: FastAPI):
    media_status = media_runtime_status()
    print("=" * 60)
    print("  VERITAS — Truth Warfare Engine (Phase 6)")
    print("=" * 60)
    if GROQ_API_KEY:
        print(f"  Groq API Key: ...{GROQ_API_KEY[-6:]}")
    else:
        print("  WARNING: GROQ_API_KEY not set!")
    if GEMINI_API_KEY:
        print(f"  Gemini API Key: ...{GEMINI_API_KEY[-6:]} (fallback)")
    if TAVILY_API_KEY:
        print(f"  Tavily API Key: ...{TAVILY_API_KEY[-6:]}")
    else:
        print("  WARNING: TAVILY_API_KEY not set")
    print(f"  LLM Provider: {agents.LLM_PROVIDER}")
    print("  WebSocket Backend: wsproto (configured for local startup)")
    print(
        "  OCR Runtime: "
        f"pytesseract={media_status['pytesseract_installed']} "
        f"opencv={media_status['opencv_installed']} "
        f"tesseract_binary={media_status['tesseract_binary_available']}"
    )
    print(f"  Vision Available: {agents.vision_available()}")
    print("  Server: http://localhost:8000")
    print("  Docs:   http://localhost:8000/docs")
    print()
    print("  Phase 6 Features:")
    print("    [+] Voice input in any language (Web Speech API)")
    print("    [+] Automatic language detection")
    print("    [+] Translation to/from 40+ languages")
    print("    [+] Detective-style voice narration output")
    print("    [+] Multi-language report generation")
    print("    [+] Standalone translate/detect-language endpoints")
    print("=" * 60)
    yield
    print("VERITAS shutting down...")


# ═══════════════════════════════════════════════════════════════════════════════
# FastAPI App
# ═══════════════════════════════════════════════════════════════════════════════

app = FastAPI(
    title="VERITAS — Truth Warfare Engine",
    description="AI-powered fact-checking with voice input/output in 40+ languages.",
    version="6.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ═══════════════════════════════════════════════════════════════════════════════
# Background Pipeline Runner
# ═══════════════════════════════════════════════════════════════════════════════

async def _run_pipeline_background(job_id: str, request: InputRequest):
    store = reports_store[job_id]
    store["status"] = "processing"
    try:
        collected_messages: list[dict] = []

        def on_message(msg: dict):
            collected_messages.append(msg)
            store["stream_messages"] = list(collected_messages)

        if "verification_mode" in request.model_fields_set:
            verification_mode = request.verification_mode
        elif "fast_mode" in request.model_fields_set:
            verification_mode = "fast" if request.fast_mode else "balanced"
        else:
            verification_mode = "deep"

        report = await run_verification_pipeline(
            input_text=request.text or request.voice_transcript or "",
            input_url=request.url,
            video_url=request.video_url,
            video_platform=request.video_platform or "youtube",
            source_language=request.source_language or "auto",
            output_language=request.output_language or "en",
            on_message=on_message,
            job_id=job_id,
            attachments=[item.model_dump() for item in request.attachments],
            fast_mode=verification_mode == "fast",
            verification_mode=verification_mode,
        )
        store["report"] = report
        store["status"] = "complete"
        store["completed_at"] = time.time()
    except Exception as exc:
        traceback.print_exc()
        store["status"] = "error"
        store["errors"].append(str(exc))
        store["stream_messages"].append({
            "type": "error", "category": "SYSTEM",
            "message": f"Pipeline failed: {exc}",
            "timestamp": time.time(),
        })


# ═══════════════════════════════════════════════════════════════════════════════
# Helper
# ═══════════════════════════════════════════════════════════════════════════════

def _get_completed_report(job_id: str) -> dict:
    if job_id not in reports_store:
        raise HTTPException(status_code=404, detail="Job not found")
    store = reports_store[job_id]
    if store["status"] != "complete":
        raise HTTPException(status_code=202, detail="Report not yet complete")
    report = store["report"]
    if not report:
        raise HTTPException(status_code=404, detail="No report data")
    return report


# ═══════════════════════════════════════════════════════════════════════════════
# Core Routes
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/")
async def root():
    return {
        "name": "VERITAS — Truth Warfare Engine",
        "version": "6.0.0", "phase": "Phase 6",
        "status": "operational",
        "llm_provider": agents.LLM_PROVIDER,
    }


@app.post("/api/verify")
async def start_verification(request: InputRequest):
    if not request.text and not request.url and not request.video_url and not request.voice_transcript:
        if not request.attachments:
            raise HTTPException(status_code=400, detail="Provide text, url, video_url, voice_transcript, or attachments")

    job_id = str(uuid.uuid4())
    reports_store[job_id] = {
        "status": "queued", "report": None,
        "stream_messages": [], "errors": [],
        "started_at": time.time(), "completed_at": None,
        "request": request.model_dump(),
        "cached_shield": None, "cached_autopsy": None,
        "cached_debunk": None, "cached_narration": {},
        "cached_translated_reports": {},
    }
    asyncio.create_task(_run_pipeline_background(job_id, request))
    return {"job_id": job_id, "status": "processing"}


class BatchRequest(BaseModel):
    items: list[InputRequest]


@app.post("/api/verify/batch")
async def start_batch_verification(request: BatchRequest):
    if not request.items:
        raise HTTPException(status_code=400, detail="No items provided")
    if len(request.items) > 10:
        raise HTTPException(status_code=400, detail="Maximum 10 items per batch")
    job_ids = []
    for item in request.items:
        if not item.text and not item.url and not item.video_url and not item.voice_transcript and not item.attachments:
            continue
        job_id = str(uuid.uuid4())
        reports_store[job_id] = {
            "status": "queued", "report": None,
            "stream_messages": [], "errors": [],
            "started_at": time.time(), "completed_at": None,
            "request": item.model_dump(),
            "cached_shield": None, "cached_autopsy": None,
            "cached_debunk": None, "cached_narration": {},
            "cached_translated_reports": {},
        }
        asyncio.create_task(_run_pipeline_background(job_id, item))
        job_ids.append(job_id)
    return {"job_ids": job_ids, "count": len(job_ids), "status": "processing"}


@app.get("/api/report/{job_id}")
async def get_report(job_id: str):
    if job_id not in reports_store:
        raise HTTPException(status_code=404, detail="Job not found")
    store = reports_store[job_id]
    if store["status"] == "complete":
        return {"status": "complete", "report": store["report"]}
    elif store["status"] == "error":
        return {"status": "error", "errors": store["errors"],
                "stream_messages": store["stream_messages"]}
    else:
        return {"status": store["status"], "message": "Still processing",
                "stream_messages": store["stream_messages"]}


# ═══════════════════════════════════════════════════════════════════════════════
# WebSocket Streaming
# ═══════════════════════════════════════════════════════════════════════════════

@app.websocket("/api/ws/{job_id}")
async def websocket_stream(websocket: WebSocket, job_id: str):
    await websocket.accept()
    if job_id not in reports_store:
        await websocket.send_json({"type": "error", "message": "Job not found"})
        await websocket.close()
        return
    store = reports_store[job_id]
    sent_count = 0
    try:
        while True:
            queue = get_message_queue(job_id)
            if queue:
                for msg in queue.drain():
                    await websocket.send_json(msg)
                    sent_count += 1
            messages = store.get("stream_messages", [])
            while sent_count < len(messages):
                await websocket.send_json(messages[sent_count])
                sent_count += 1
            if store["status"] == "complete":
                if queue:
                    for msg in queue.drain():
                        await websocket.send_json(msg)
                messages = store.get("stream_messages", [])
                while sent_count < len(messages):
                    await websocket.send_json(messages[sent_count])
                    sent_count += 1
                await websocket.send_json({"type": "complete", "report": store["report"]})
                break
            elif store["status"] == "error":
                await websocket.send_json({
                    "type": "error",
                    "message": "; ".join(store.get("errors", ["Unknown error"])),
                })
                break
            await asyncio.sleep(0.2)
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        try:
            await websocket.send_json({"type": "error", "message": str(exc)})
        except Exception:
            pass


@app.websocket("/api/stream-verification/{job_id}")
async def websocket_stream_alias(websocket: WebSocket, job_id: str):
    await websocket_stream(websocket, job_id)


# ═══════════════════════════════════════════════════════════════════════════════
# Action Button Routes (with caching)
# ═══════════════════════════════════════════════════════════════════════════════

@app.post("/api/report/{job_id}/shield")
async def generate_shield(job_id: str):
    report = _get_completed_report(job_id)
    store = reports_store[job_id]
    if store.get("cached_shield"):
        return {"status": "success", "shield": store["cached_shield"], "cached": True}
    try:
        shield = await agents.generate_truth_shield(report)
        store["cached_shield"] = shield
        return {"status": "success", "shield": shield, "cached": False}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/report/{job_id}/autopsy")
async def generate_autopsy(job_id: str):
    report = _get_completed_report(job_id)
    store = reports_store[job_id]
    if store.get("cached_autopsy"):
        return {"status": "success", "autopsy": store["cached_autopsy"], "cached": True}
    url = report.get("input_url", "")
    false_claims = [
        v.get("claim", {})
        for v in report.get("verdicts", [])
        if v.get("verdict") in ("FALSE", "PARTIALLY TRUE")
    ]
    all_sources: list[dict] = []
    for v in report.get("verdicts", []):
        all_sources.extend(v.get("sources", []))
    try:
        autopsy = await agents.generate_deep_autopsy(url, false_claims, all_sources)
        store["cached_autopsy"] = autopsy
        return {"status": "success", "autopsy": autopsy, "cached": False}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/report/{job_id}/debunk")
async def generate_debunk(job_id: str):
    report = _get_completed_report(job_id)
    store = reports_store[job_id]
    if store.get("cached_debunk"):
        return {"status": "success", "debunk": store["cached_debunk"], "cached": True}
    try:
        debunk = await agents.generate_debunk_arsenal(report.get("input_text", ""), report)
        store["cached_debunk"] = debunk
        return {"status": "success", "debunk": debunk, "cached": False}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/report/{job_id}/all-actions")
async def generate_all_actions(job_id: str):
    report = _get_completed_report(job_id)
    store = reports_store[job_id]
    url = report.get("input_url", "")
    false_claims = [
        v.get("claim", {})
        for v in report.get("verdicts", [])
        if v.get("verdict") in ("FALSE", "PARTIALLY TRUE")
    ]
    all_sources: list[dict] = []
    for v in report.get("verdicts", []):
        all_sources.extend(v.get("sources", []))

    async def get_shield():
        if store.get("cached_shield"):
            return store["cached_shield"]
        r = await agents.generate_truth_shield(report)
        store["cached_shield"] = r
        return r

    async def get_autopsy():
        if store.get("cached_autopsy"):
            return store["cached_autopsy"]
        r = await agents.generate_deep_autopsy(url, false_claims, all_sources)
        store["cached_autopsy"] = r
        return r

    async def get_debunk():
        if store.get("cached_debunk"):
            return store["cached_debunk"]
        r = await agents.generate_debunk_arsenal(report.get("input_text", ""), report)
        store["cached_debunk"] = r
        return r

    results = await asyncio.gather(get_shield(), get_autopsy(), get_debunk(), return_exceptions=True)
    return {
        "status": "success",
        "shield": results[0] if not isinstance(results[0], Exception) else {"error": str(results[0])},
        "autopsy": results[1] if not isinstance(results[1], Exception) else {"error": str(results[1])},
        "debunk": results[2] if not isinstance(results[2], Exception) else {"error": str(results[2])},
    }


# ═══════════════════════════════════════════════════════════════════════════════
# PHASE 6: Voice / Narration / Translation Endpoints
# ═══════════════════════════════════════════════════════════════════════════════

class NarrateRequest(BaseModel):
    language: str = "en"


@app.post("/api/report/{job_id}/narrate")
async def generate_narration(job_id: str, request: NarrateRequest):
    report = _get_completed_report(job_id)
    store = reports_store[job_id]
    cached_narrations = store.get("cached_narration", {})
    if request.language in cached_narrations:
        return {"status": "success", "narration": cached_narrations[request.language], "cached": True}
    try:
        narration = await agents.generate_voice_narration(report, request.language)
        cached_narrations[request.language] = narration
        store["cached_narration"] = cached_narrations
        return {"status": "success", "narration": narration, "cached": False}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


class TranslateRequest(BaseModel):
    text: str
    source_language: str = "auto"
    target_language: str = "en"


@app.post("/api/translate")
async def translate_endpoint(request: TranslateRequest):
    """Standalone translation endpoint — translate any text between languages."""
    if not request.text.strip():
        raise HTTPException(status_code=400, detail="No text provided")
    if agents.LLM_PROVIDER == "none":
        raise HTTPException(status_code=503, detail="No LLM provider configured")

    try:
        source = request.source_language
        if source == "auto":
            source = await agents.detect_language(request.text[:500])

        if source == request.target_language:
            return {
                "status": "success",
                "translated_text": request.text,
                "source_language": source,
                "target_language": request.target_language,
                "was_translated": False,
            }

        translated = await agents.translate_text(request.text, source, request.target_language)
        return {
            "status": "success",
            "translated_text": translated,
            "source_language": source,
            "target_language": request.target_language,
            "was_translated": True,
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


class DetectLanguageRequest(BaseModel):
    text: str


@app.post("/api/detect-language")
async def detect_language_endpoint(request: DetectLanguageRequest):
    """Detect the language of input text."""
    if not request.text.strip():
        raise HTTPException(status_code=400, detail="No text provided")
    if agents.LLM_PROVIDER == "none":
        raise HTTPException(status_code=503, detail="No LLM provider configured")
    try:
        lang = await agents.detect_language(request.text[:500])
        lang_name = await agents.get_language_name(lang)
        return {
            "status": "success",
            "language_code": lang,
            "language_name": lang_name,
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


class TranslateReportRequest(BaseModel):
    language: str = "en"


@app.post("/api/report/{job_id}/translate")
async def translate_report_endpoint(job_id: str, request: TranslateReportRequest):
    """Translate the entire report summary and key findings to another language."""
    report = _get_completed_report(job_id)
    store = reports_store[job_id]

    cached = store.get("cached_translated_reports", {})
    if request.language in cached:
        return {"status": "success", "translated": cached[request.language], "cached": True}

    try:
        translated = await agents.translate_report(report, request.language)
        cached[request.language] = translated
        store["cached_translated_reports"] = cached
        return {"status": "success", "translated": translated, "cached": False}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


# ═══════════════════════════════════════════════════════════════════════════════
# Utility Routes
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/health")
async def health_check():
    media_status = media_runtime_status()
    youtube_status = youtube_runtime_status()
    return {
        "status": "healthy", "version": "6.0.0", "phase": "Phase 6",
        "active_jobs": sum(1 for s in reports_store.values() if s.get("status") == "processing"),
        "completed_jobs": sum(1 for s in reports_store.values() if s.get("status") == "complete"),
        "total_jobs": len(reports_store),
        "llm_provider": agents.LLM_PROVIDER,
        "groq_configured": bool(GROQ_API_KEY),
        "gemini_configured": bool(GEMINI_API_KEY),
        "tavily_configured": bool(TAVILY_API_KEY),
        "pytesseract_installed": media_status["pytesseract_installed"],
        "opencv_installed": media_status["opencv_installed"],
        "tesseract_binary_available": media_status["tesseract_binary_available"],
        "vision_available": agents.vision_available(),
        "youtube_transcript_api_installed": youtube_status["youtube_transcript_api_installed"],
        "websocket_backend": "wsproto",
    }


@app.get("/api/languages")
async def list_supported_languages():
    """List all languages supported for voice input/output and translation."""
    return {
        "languages": [
            {"code": "en", "name": "English", "voice_input": True, "voice_output": True},
            {"code": "es", "name": "Spanish", "voice_input": True, "voice_output": True},
            {"code": "hi", "name": "Hindi", "voice_input": True, "voice_output": True},
            {"code": "fr", "name": "French", "voice_input": True, "voice_output": True},
            {"code": "de", "name": "German", "voice_input": True, "voice_output": True},
            {"code": "zh", "name": "Chinese", "voice_input": True, "voice_output": True},
            {"code": "ar", "name": "Arabic", "voice_input": True, "voice_output": True},
            {"code": "ja", "name": "Japanese", "voice_input": True, "voice_output": True},
            {"code": "pt", "name": "Portuguese", "voice_input": True, "voice_output": True},
            {"code": "ko", "name": "Korean", "voice_input": True, "voice_output": True},
            {"code": "ru", "name": "Russian", "voice_input": True, "voice_output": True},
            {"code": "it", "name": "Italian", "voice_input": True, "voice_output": True},
            {"code": "nl", "name": "Dutch", "voice_input": True, "voice_output": True},
            {"code": "tr", "name": "Turkish", "voice_input": True, "voice_output": True},
            {"code": "pl", "name": "Polish", "voice_input": True, "voice_output": True},
            {"code": "sv", "name": "Swedish", "voice_input": True, "voice_output": True},
            {"code": "da", "name": "Danish", "voice_input": True, "voice_output": True},
            {"code": "fi", "name": "Finnish", "voice_input": True, "voice_output": True},
            {"code": "th", "name": "Thai", "voice_input": True, "voice_output": True},
            {"code": "vi", "name": "Vietnamese", "voice_input": True, "voice_output": True},
            {"code": "id", "name": "Indonesian", "voice_input": True, "voice_output": True},
            {"code": "ms", "name": "Malay", "voice_input": True, "voice_output": True},
            {"code": "bn", "name": "Bengali", "voice_input": True, "voice_output": True},
            {"code": "ta", "name": "Tamil", "voice_input": True, "voice_output": True},
            {"code": "te", "name": "Telugu", "voice_input": True, "voice_output": True},
            {"code": "ur", "name": "Urdu", "voice_input": True, "voice_output": True},
            {"code": "uk", "name": "Ukrainian", "voice_input": True, "voice_output": True},
            {"code": "el", "name": "Greek", "voice_input": True, "voice_output": True},
            {"code": "he", "name": "Hebrew", "voice_input": True, "voice_output": True},
            {"code": "ro", "name": "Romanian", "voice_input": True, "voice_output": True},
        ]
    }


@app.get("/api/jobs")
async def list_jobs():
    jobs = []
    for job_id, store in reports_store.items():
        elapsed = None
        if store.get("started_at"):
            end = store.get("completed_at") or time.time()
            elapsed = round(end - store["started_at"], 1)
        jobs.append({
            "job_id": job_id,
            "status": store.get("status", "unknown"),
            "started_at": store.get("started_at"),
            "completed_at": store.get("completed_at"),
            "elapsed_seconds": elapsed,
            "message_count": len(store.get("stream_messages", [])),
            "error_count": len(store.get("errors", [])),
            "has_cached_shield": store.get("cached_shield") is not None,
            "has_cached_autopsy": store.get("cached_autopsy") is not None,
            "has_cached_debunk": store.get("cached_debunk") is not None,
        })
    return {"jobs": jobs, "total": len(jobs)}


@app.delete("/api/jobs/{job_id}")
async def delete_job(job_id: str):
    if job_id not in reports_store:
        raise HTTPException(status_code=404, detail="Job not found")
    store = reports_store[job_id]
    if store["status"] == "processing":
        raise HTTPException(status_code=409, detail="Cannot delete running job")
    del reports_store[job_id]
    remove_message_queue(job_id)
    return {"status": "deleted", "job_id": job_id}


@app.delete("/api/jobs")
async def clear_completed_jobs():
    removed = []
    for job_id in list(reports_store.keys()):
        if reports_store[job_id]["status"] in ("complete", "error"):
            del reports_store[job_id]
            remove_message_queue(job_id)
            removed.append(job_id)
    return {"status": "cleared", "removed_count": len(removed)}


@app.get("/api/radar")
async def get_misinfo_radar(limit: int = 6):
    try:
        items = await fetch_trending_claims(limit=limit)
        return {"status": "success", "items": items}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    traceback.print_exc()
    return JSONResponse(status_code=500, content={"status": "error", "detail": str(exc)})


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False, log_level="info", ws="wsproto")

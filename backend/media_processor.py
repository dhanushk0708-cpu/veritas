"""
Media ingestion utilities for hybrid OCR + vision multimodal verification.
"""

from __future__ import annotations

import base64
import io
import os
import re
import shutil
from typing import Awaitable, Callable, Optional

from PIL import Image, ImageEnhance, ImageFilter, ImageOps, ImageStat

try:
    import cv2
    import numpy as np

    HAS_OPENCV = True
except Exception:
    cv2 = None
    np = None
    HAS_OPENCV = False

try:
    import pytesseract

    HAS_TESSERACT = True
except Exception:
    pytesseract = None
    HAS_TESSERACT = False

from scaling_engine import merge_claims, process_batches


ClaimExtractor = Callable[[str], Awaitable[list[dict]]]
VisionExtractor = Callable[[bytes, str], Awaitable[dict]]


def _decode_payload(payload: str) -> bytes:
    raw = payload.split(",", 1)[1] if "," in payload else payload
    return base64.b64decode(raw)


def _find_tesseract_binary() -> Optional[str]:
    if not HAS_TESSERACT or pytesseract is None:
        return None

    configured = getattr(pytesseract.pytesseract, "tesseract_cmd", "")
    if configured and os.path.exists(configured):
        return configured

    discovered = shutil.which("tesseract")
    if discovered:
        return discovered

    common_paths = [
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ]
    for path in common_paths:
        if os.path.exists(path):
            return path
    return None


def media_runtime_status() -> dict:
    return {
        "pytesseract_installed": HAS_TESSERACT,
        "opencv_installed": HAS_OPENCV,
        "tesseract_binary_available": bool(_find_tesseract_binary()),
    }


def _pil_enhance(image: Image.Image, contrast: float = 2.2, sharpness: float = 1.4) -> Image.Image:
    grayscale = ImageOps.grayscale(image)
    contrasted = ImageEnhance.Contrast(grayscale).enhance(contrast)
    sharpened = ImageEnhance.Sharpness(contrasted).enhance(sharpness)
    return ImageOps.autocontrast(sharpened)


def _resize_for_text(image: Image.Image, target_long_edge: int = 2200) -> Image.Image:
    width, height = image.size
    longest_edge = max(width, height)
    if longest_edge >= target_long_edge:
        return image
    scale = target_long_edge / max(longest_edge, 1)
    resized = image.resize((int(width * scale), int(height * scale)), Image.Resampling.LANCZOS)
    return resized


def preprocess_image(payload: str | bytes, image_kind: str = "image") -> dict:
    image_bytes = _decode_payload(payload) if isinstance(payload, str) else payload
    source_image = Image.open(io.BytesIO(image_bytes)).convert("RGB")

    working = _resize_for_text(source_image, target_long_edge=2400 if image_kind == "screenshot" else 1800)
    variants: list[tuple[str, Image.Image]] = []

    if HAS_OPENCV and np is not None and cv2 is not None:
        np_image = np.array(working)
        gray = cv2.cvtColor(np_image, cv2.COLOR_RGB2GRAY)
        denoised = cv2.fastNlMeansDenoising(gray)

        variants.append(("gray", Image.fromarray(gray)))
        variants.append(("denoised", Image.fromarray(denoised)))

        adaptive = cv2.adaptiveThreshold(
            denoised,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY,
            31,
            11,
        )
        variants.append(("adaptive_threshold", Image.fromarray(adaptive)))

        _, otsu = cv2.threshold(denoised, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        variants.append(("otsu_threshold", Image.fromarray(otsu)))
    else:
        enhanced = _pil_enhance(working)
        threshold = enhanced.point(lambda pixel: 255 if pixel > 155 else 0)
        variants.extend(
            [
                ("enhanced", enhanced),
                ("threshold", threshold),
            ]
        )

    variants.insert(0, ("base", working))

    buffer = io.BytesIO()
    working.save(buffer, format="PNG")
    return {
        "source_image": source_image,
        "image": working,
        "image_bytes": buffer.getvalue(),
        "width": source_image.width,
        "height": source_image.height,
        "variants": variants,
    }


def classify_image(preprocessed: dict, image_kind: str = "image") -> dict:
    image = preprocessed["image"]
    width, height = image.size
    aspect_ratio = width / max(height, 1)

    edge_metric = 0.0
    saturation_metric = 0.0
    if HAS_OPENCV and np is not None and cv2 is not None:
        np_image = np.array(image)
        gray = cv2.cvtColor(np_image, cv2.COLOR_RGB2GRAY)
        edges = cv2.Canny(gray, 50, 150)
        edge_metric = float(edges.mean() / 255)
        hsv = cv2.cvtColor(np_image, cv2.COLOR_RGB2HSV)
        saturation_metric = float(hsv[:, :, 1].mean() / 255)
    else:
        gray = ImageOps.grayscale(image)
        edge_image = gray.filter(ImageFilter.FIND_EDGES)
        edge_metric = float(ImageStat.Stat(edge_image).mean[0] / 255)
        saturation_metric = float(ImageStat.Stat(ImageEnhance.Color(image).enhance(1.0)).stddev[0] / 255)

    text_heavy = edge_metric >= 0.12 and saturation_metric <= 0.24
    if image_kind == "screenshot":
        media_type = "screenshot"
    elif text_heavy and aspect_ratio >= 1.2:
        media_type = "screenshot"
    elif text_heavy:
        media_type = "text_document"
    elif aspect_ratio >= 1.55:
        media_type = "video_frame"
    else:
        media_type = "photo"

    return {
        "media_type": media_type,
        "text_heavy": text_heavy or media_type in {"screenshot", "text_document"},
        "aspect_ratio": round(aspect_ratio, 3),
        "edge_metric": round(edge_metric, 3),
        "saturation_metric": round(saturation_metric, 3),
    }


def _clean_ocr_text(text: str) -> str:
    cleaned = re.sub(r"[ \t]+", " ", text)
    cleaned = re.sub(r"\s+\n", "\n", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _run_ocr_variant(image: Image.Image, psm: int) -> dict:
    if not HAS_TESSERACT or pytesseract is None:
        return {"text": "", "confidence": 0.0, "notes": ["pytesseract unavailable."]}

    binary = _find_tesseract_binary()
    if not binary:
        return {"text": "", "confidence": 0.0, "notes": ["Tesseract binary not found."]}

    pytesseract.pytesseract.tesseract_cmd = binary
    config = f"--oem 3 --psm {psm}"
    data = pytesseract.image_to_data(image, config=config, output_type=pytesseract.Output.DICT)

    tokens: list[str] = []
    confidences: list[float] = []
    for token, confidence in zip(data.get("text", []), data.get("conf", [])):
        text = str(token or "").strip()
        if not text:
            continue
        try:
            conf_value = float(confidence)
        except Exception:
            conf_value = -1.0
        if conf_value >= 0:
            confidences.append(conf_value)
        if conf_value >= 20:
            tokens.append(text)

    text = _clean_ocr_text(" ".join(tokens))
    average_confidence = sum(confidences) / len(confidences) if confidences else 0.0
    return {
        "text": text,
        "confidence": round(average_confidence, 2),
        "notes": [],
    }


def extract_text_ocr(
    payload: str | bytes,
    image_kind: str = "image",
    preprocessed: Optional[dict] = None,
    media_context: Optional[dict] = None,
) -> dict:
    processed = preprocessed or preprocess_image(payload, image_kind=image_kind)
    context = media_context or classify_image(processed, image_kind=image_kind)
    runtime = media_runtime_status()

    if not runtime["pytesseract_installed"]:
        return {
            "text": "",
            "width": processed["width"],
            "height": processed["height"],
            "bytes": processed["image_bytes"],
            "confidence": 0.0,
            "recovery_mode": "ocr_unavailable",
            "notes": ["pytesseract is not installed in the active backend environment."],
            "partial_text": True,
        }
    if not runtime["tesseract_binary_available"]:
        return {
            "text": "",
            "width": processed["width"],
            "height": processed["height"],
            "bytes": processed["image_bytes"],
            "confidence": 0.0,
            "recovery_mode": "tesseract_binary_missing",
            "notes": ["Tesseract OCR binary is not installed or not on PATH."],
            "partial_text": True,
        }

    psms = [6, 11, 12] if context.get("text_heavy") else [6, 11]
    best = {"text": "", "confidence": 0.0, "variant": "", "psm": 0}
    notes: list[str] = []

    for variant_name, variant_image in processed["variants"]:
        for psm in psms:
            try:
                candidate = _run_ocr_variant(variant_image, psm)
            except Exception as exc:
                notes.append(f"OCR {variant_name}/psm{psm} failed: {exc}")
                continue

            text = candidate["text"]
            confidence = float(candidate["confidence"])
            score = len(text) + (confidence * 5)
            current_score = len(best["text"]) + (float(best["confidence"]) * 5)
            if text and score > current_score:
                best = {
                    "text": text,
                    "confidence": confidence,
                    "variant": variant_name,
                    "psm": psm,
                }

    partial_text = not best["text"] or best["confidence"] < 45 or len(best["text"]) < 80
    recovery_mode = "multi_pass_ocr" if best["text"] else "insufficient_recovery"
    if best["text"]:
        notes.append(f"Best OCR pass used {best['variant']} with psm {best['psm']}.")
    if partial_text:
        notes.append("Recovered text may be partial, clipped, or low confidence.")

    return {
        "text": best["text"],
        "width": processed["width"],
        "height": processed["height"],
        "bytes": processed["image_bytes"],
        "confidence": round(float(best["confidence"]), 2),
        "recovery_mode": recovery_mode,
        "notes": notes,
        "partial_text": partial_text,
    }


def _build_claim_objects(
    claims: list[dict],
    source_hint: str,
    claim_origin: str,
    headline: str = "",
    partial_text: bool = False,
) -> list[dict]:
    decorated: list[dict] = []
    for claim in claims:
        item = dict(claim)
        item["claim_origin"] = claim_origin
        item["source_hint"] = source_hint or item.get("source_hint")
        search_hints = [item.get("text", "")]
        if headline and len(headline) <= 120:
            search_hints.append(f'"{headline}"')
        if source_hint:
            search_hints.append(f"{item.get('text', '')} {source_hint}")
            if headline and len(headline) <= 100:
                search_hints.append(f'"{headline}" {source_hint}')
        item["search_hints"] = [hint for hint in dict.fromkeys(h for h in search_hints if h)]
        if partial_text:
            item["decision_note"] = "The screenshot text appears partial or clipped, so VERITAS is holding details cautiously."
        decorated.append(item)
    return decorated


async def extract_claims_from_image(
    payload: str | bytes,
    extractor: ClaimExtractor,
    vision_extractor: Optional[VisionExtractor] = None,
    image_kind: str = "image",
) -> dict:
    processed = preprocess_image(payload, image_kind=image_kind)
    classification = classify_image(processed, image_kind=image_kind)
    ocr_result = extract_text_ocr(
        payload,
        image_kind=image_kind,
        preprocessed=processed,
        media_context=classification,
    )

    ocr_claims: list[dict] = []
    ocr_text = ocr_result["text"]
    if ocr_text:
        if len(ocr_text) > 4500:
            scaled = await process_batches(ocr_text, extractor=extractor, claim_limit=12)
            ocr_claims = scaled["claims"]
            scaling = {k: v for k, v in scaled.items() if k != "claims"}
        else:
            ocr_claims = await extractor(ocr_text)
            scaling = {"chunk_count": 1, "batch_count": 1, "estimated_tokens": max(1, len(ocr_text) // 4)}
    else:
        scaling = {"chunk_count": 0, "batch_count": 0, "estimated_tokens": 0}

    should_use_vision = bool(
        vision_extractor
        and (
            classification.get("media_type") in {"screenshot", "text_document", "video_frame"}
            or not ocr_text
            or float(ocr_result.get("confidence", 0.0)) < 55
        )
    )

    vision_result = {
        "media_type": classification.get("media_type", image_kind),
        "headline": "",
        "source_hint": "",
        "claims": [],
        "summary": "",
        "partial_text": False,
        "notes": [],
    }
    if should_use_vision and vision_extractor:
        vision_result = await vision_extractor(processed["image_bytes"], classification.get("media_type", image_kind))

    source_hint = vision_result.get("source_hint", "")
    headline = vision_result.get("headline", "")
    partial_text = bool(ocr_result.get("partial_text")) or bool(vision_result.get("partial_text"))

    ocr_claims = _build_claim_objects(
        ocr_claims,
        source_hint=source_hint,
        claim_origin=f"{classification.get('media_type', image_kind)}_ocr",
        headline=headline,
        partial_text=partial_text,
    )

    vision_claims = [
        {
            "text": claim_text,
            "category": "factual",
            "depends_on": [],
            "is_temporal": False,
            "temporal_context": None,
        }
        for claim_text in vision_result.get("claims", [])
    ]
    vision_claims = _build_claim_objects(
        vision_claims,
        source_hint=source_hint,
        claim_origin=f"{vision_result.get('media_type', classification.get('media_type', image_kind))}_vision",
        headline=headline,
        partial_text=partial_text,
    )

    merged_claims = merge_claims([ocr_claims, vision_claims], claim_limit=12) if (ocr_claims or vision_claims) else []
    text = ocr_text or vision_result.get("summary", "") or headline

    extraction_notes = []
    extraction_notes.extend(classification_note for classification_note in [
        f"Classified as {vision_result.get('media_type', classification.get('media_type', image_kind))}.",
    ])
    extraction_notes.extend(ocr_result.get("notes", []))
    extraction_notes.extend(vision_result.get("notes", []))
    if not merged_claims and not text:
        extraction_notes.append("Insufficient text recovery for dependable verification.")

    if merged_claims and not scaling.get("chunk_count"):
        scaling = {"chunk_count": 1, "batch_count": 1, "estimated_tokens": max(1, len(text) // 4)}

    return {
        "text": text,
        "claims": merged_claims,
        "scaling": scaling,
        "dimensions": {"width": processed["width"], "height": processed["height"]},
        "media_type": vision_result.get("media_type", classification.get("media_type", image_kind)),
        "ocr_confidence": float(ocr_result.get("confidence", 0.0)),
        "vision_used": should_use_vision and bool(vision_result.get("claims") or vision_result.get("summary") or vision_result.get("source_hint")),
        "text_recovery_mode": (
            "hybrid_ocr_vision"
            if ocr_text and should_use_vision
            else "vision_only"
            if should_use_vision and not ocr_text
            else ocr_result.get("recovery_mode", "insufficient_recovery")
        ),
        "extraction_notes": extraction_notes,
        "source_hint": source_hint,
        "partial_text": partial_text,
    }

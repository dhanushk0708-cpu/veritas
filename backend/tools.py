"""
VERITAS Tools — Scraping, searching, scoring, text analysis utilities
PHASE 4: Added publisher forensics (scrape_publisher_profile, count_site_articles,
         check_author_bylines, detect_ad_density), enhanced copy network analysis.
"""

from __future__ import annotations

import asyncio
import re
import statistics
from datetime import datetime, timedelta
from io import BytesIO
from typing import Optional
from urllib.parse import urlparse, quote_plus, urljoin

import httpx
from bs4 import BeautifulSoup, Comment

from config import (
    DEFAULT_AUTHORITY_SCORE,
    HEDGE_WORDS,
    KNOWN_LEGITIMATE_DOMAINS,
    SERPAPI_KEY,
    SOURCE_AUTHORITY,
    TAVILY_API_KEY,
    TRANSITION_WORDS,
)


# ═══════════════════════════════════════════════════════════════════════════════
# URL Scraping
# ═══════════════════════════════════════════════════════════════════════════════

async def scrape_url(url: str) -> dict:
    result = {
        "title": "", "text": "", "images": [], "author": "",
        "date": "", "meta": "", "canonical_url": url,
    }
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
    }
    try:
        async with httpx.AsyncClient(
            follow_redirects=True, timeout=20.0, verify=False
        ) as client:
            response = await client.get(url, headers=headers)
            response.raise_for_status()
            html = response.text
    except Exception as exc:
        result["text"] = f"[Scrape error: {exc}]"
        return result

    soup = BeautifulSoup(html, "lxml")
    for tag in soup.find_all(
        ["script", "style", "nav", "footer", "header", "aside", "iframe", "noscript"]
    ):
        tag.decompose()
    for comment in soup.find_all(string=lambda t: isinstance(t, Comment)):
        comment.extract()

    og_title = soup.find("meta", property="og:title")
    if og_title and og_title.get("content"):
        result["title"] = og_title["content"].strip()
    elif soup.title and soup.title.string:
        result["title"] = soup.title.string.strip()
    else:
        h1 = soup.find("h1")
        if h1:
            result["title"] = h1.get_text(strip=True)

    meta_desc = soup.find("meta", attrs={"name": "description"}) or soup.find(
        "meta", property="og:description"
    )
    if meta_desc and meta_desc.get("content"):
        result["meta"] = meta_desc["content"].strip()

    canonical = soup.find("link", rel="canonical")
    if canonical and canonical.get("href"):
        result["canonical_url"] = canonical["href"]

    author_meta = (
        soup.find("meta", attrs={"name": "author"})
        or soup.find("meta", property="article:author")
        or soup.find("meta", attrs={"name": "sailthru.author"})
    )
    if author_meta and author_meta.get("content"):
        result["author"] = author_meta["content"].strip()
    else:
        author_tag = soup.find(class_=re.compile(r"author|byline", re.I))
        if author_tag:
            result["author"] = author_tag.get_text(strip=True)[:200]

    date_meta = (
        soup.find("meta", property="article:published_time")
        or soup.find("meta", attrs={"name": "date"})
        or soup.find("meta", attrs={"name": "publish-date"})
        or soup.find("time")
    )
    if date_meta:
        if date_meta.name == "time":
            result["date"] = (
                date_meta.get("datetime", "") or date_meta.get_text(strip=True)
            )
        else:
            result["date"] = date_meta.get("content", "").strip()

    images: list[str] = []
    for img in soup.find_all("img", src=True):
        src = img["src"]
        if src.startswith("//"):
            src = "https:" + src
        elif src.startswith("/"):
            parsed = urlparse(url)
            src = f"{parsed.scheme}://{parsed.netloc}{src}"
        width = img.get("width", "")
        height = img.get("height", "")
        if width and width.isdigit() and int(width) < 200:
            continue
        if height and height.isdigit() and int(height) < 200:
            continue
        lower_src = src.lower()
        if any(
            skip in lower_src
            for skip in [
                "logo", "icon", "favicon", "avatar", "badge",
                "button", "pixel", "tracking", ".svg", "1x1",
            ]
        ):
            continue
        if src not in images:
            images.append(src)
    result["images"] = images[:20]

    article_tag = soup.find("article")
    container = article_tag if article_tag else soup.body if soup.body else soup
    paragraphs: list[str] = []
    for p in container.find_all(["p", "h2", "h3", "blockquote", "li"]):
        text = p.get_text(separator=" ", strip=True)
        if len(text) > 30:
            paragraphs.append(text)
    if not paragraphs and container:
        full_text = container.get_text(separator="\n", strip=True)
        paragraphs = [
            line.strip() for line in full_text.split("\n") if len(line.strip()) > 30
        ]
    result["text"] = "\n\n".join(paragraphs)
    return result


# ═══════════════════════════════════════════════════════════════════════════════
# Search — Tavily (primary)
# ═══════════════════════════════════════════════════════════════════════════════

async def search_tavily(query: str, max_results: int = 8) -> list[dict]:
    if not TAVILY_API_KEY:
        return []
    url = "https://api.tavily.com/search"
    payload = {
        "api_key": TAVILY_API_KEY,
        "query": query,
        "search_depth": "advanced",
        "max_results": max_results,
        "include_raw_content": True,
    }
    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(url, json=payload)
                resp.raise_for_status()
                data = resp.json()
            results: list[dict] = []
            for item in data.get("results", []):
                results.append({
                    "url": item.get("url", ""),
                    "title": item.get("title", ""),
                    "content": item.get("content", ""),
                    "score": item.get("score", 0.0),
                    "raw_content": (item.get("raw_content") or "")[:3000],
                })
            return results
        except httpx.HTTPStatusError as exc:
            last_exc = exc
            status_code = exc.response.status_code if exc.response is not None else None
            if status_code and 400 <= status_code < 500 and status_code != 429:
                print(f"[Tavily] Client error {status_code}; skipping retries and using fallback search.")
                return []
            await asyncio.sleep(2 ** attempt)
        except Exception as exc:
            last_exc = exc
            await asyncio.sleep(2 ** attempt)
    print(f"[Tavily] All retries failed: {last_exc}")
    return []


async def search_tavily_dated(
    query: str, max_results: int = 5, days_back: int = 30,
) -> list[dict]:
    if not TAVILY_API_KEY:
        return []
    url = "https://api.tavily.com/search"
    payload = {
        "api_key": TAVILY_API_KEY,
        "query": query,
        "search_depth": "advanced",
        "max_results": max_results,
        "include_raw_content": False,
        "days": days_back,
    }
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
        results: list[dict] = []
        for item in data.get("results", []):
            results.append({
                "url": item.get("url", ""),
                "title": item.get("title", ""),
                "content": item.get("content", ""),
                "score": item.get("score", 0.0),
                "published_date": item.get("published_date", ""),
            })
        return results
    except httpx.HTTPStatusError as exc:
        status_code = exc.response.status_code if exc.response is not None else None
        if status_code and 400 <= status_code < 500 and status_code != 429:
            print(f"[Tavily dated] Client error {status_code}; skipping dated Tavily search.")
            return []
        print(f"[Tavily dated] Search failed: {exc}")
        return []
    except Exception as exc:
        print(f"[Tavily dated] Search failed: {exc}")
        return []


# ═══════════════════════════════════════════════════════════════════════════════
# Search — DuckDuckGo (fallback)
# ═══════════════════════════════════════════════════════════════════════════════

async def search_duckduckgo(query: str, max_results: int = 8) -> list[dict]:
    try:
        try:
            from ddgs import DDGS
        except Exception:
            from duckduckgo_search import DDGS
        results: list[dict] = []
        with DDGS() as ddgs:
            hits = list(ddgs.text(query, max_results=max_results))
            for item in hits:
                results.append({
                    "url": item.get("href", ""),
                    "title": item.get("title", ""),
                    "content": item.get("body", ""),
                    "score": 0.5,
                    "raw_content": item.get("body", ""),
                })
        return results
    except Exception as exc:
        print(f"[DuckDuckGo] Search failed: {exc}")
        return []


# ═══════════════════════════════════════════════════════════════════════════════
# Source Authority Scoring
# ═══════════════════════════════════════════════════════════════════════════════

def extract_domain(url: str) -> str:
    try:
        parsed = urlparse(url)
        hostname = parsed.hostname or ""
        if hostname.startswith("www."):
            hostname = hostname[4:]
        return hostname.lower()
    except Exception:
        return ""


def score_source_authority(url_or_domain: str) -> float:
    domain = extract_domain(url_or_domain) if "://" in url_or_domain else url_or_domain.lower()
    if domain in SOURCE_AUTHORITY:
        return SOURCE_AUTHORITY[domain]
    parts = domain.split(".")
    for i in range(len(parts) - 1):
        parent = ".".join(parts[i:])
        if parent in SOURCE_AUTHORITY:
            return SOURCE_AUTHORITY[parent]
    if domain.endswith(".gov"):
        return 0.88
    if domain.endswith(".edu"):
        return 0.75
    if domain.endswith(".org"):
        return 0.50
    return DEFAULT_AUTHORITY_SCORE


# ═══════════════════════════════════════════════════════════════════════════════
# Text Similarity
# ═══════════════════════════════════════════════════════════════════════════════

STOP_WORDS = frozenset({
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would", "shall",
    "should", "may", "might", "must", "can", "could", "to", "of", "in",
    "for", "on", "with", "at", "by", "from", "as", "into", "through",
    "during", "before", "after", "above", "below", "between", "out",
    "off", "over", "under", "again", "further", "then", "once", "and",
    "but", "or", "nor", "not", "so", "yet", "both", "either", "neither",
    "each", "every", "all", "any", "few", "more", "most", "other",
    "some", "such", "no", "only", "own", "same", "than", "too", "very",
    "just", "because", "if", "when", "where", "while", "how", "what",
    "which", "who", "whom", "this", "that", "these", "those", "i", "me",
    "my", "we", "our", "you", "your", "he", "him", "his", "she", "her",
    "it", "its", "they", "them", "their", "about", "up",
})


def _tokenise(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {w for w in words if w not in STOP_WORDS and len(w) > 2}


def calculate_text_similarity(text1: str, text2: str) -> float:
    words1 = _tokenise(text1)
    words2 = _tokenise(text2)
    if not words1 or not words2:
        return 0.0
    intersection = words1 & words2
    union = words1 | words2
    return len(intersection) / len(union) if union else 0.0


# ═══════════════════════════════════════════════════════════════════════════════
# Source Independence Checking
# ═══════════════════════════════════════════════════════════════════════════════

def check_source_independence(sources: list[dict]) -> dict:
    n = len(sources)
    if n == 0:
        return {
            "independent_count": 0, "total_count": 0,
            "amplification_ratio": 1.0, "circular_reporting": False,
            "clusters": [], "similarity_pairs": [],
        }
    if n == 1:
        return {
            "independent_count": 1, "total_count": 1,
            "amplification_ratio": 1.0, "circular_reporting": False,
            "clusters": [[0]], "similarity_pairs": [],
        }
    similarity_threshold = 0.6
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    similarity_pairs: list[dict] = []
    for i in range(n):
        for j in range(i + 1, n):
            text_i = sources[i].get("content", "") or sources[i].get("snippet", "")
            text_j = sources[j].get("content", "") or sources[j].get("snippet", "")
            sim = calculate_text_similarity(text_i, text_j)
            similarity_pairs.append({
                "source_a": i, "source_b": j,
                "source_a_url": sources[i].get("url", ""),
                "source_b_url": sources[j].get("url", ""),
                "similarity": round(sim, 3),
            })
            if sim >= similarity_threshold:
                union(i, j)

    cluster_map: dict[int, list[int]] = {}
    for idx in range(n):
        root = find(idx)
        cluster_map.setdefault(root, []).append(idx)
    clusters = list(cluster_map.values())
    independent_count = len(clusters)
    amplification_ratio = n / independent_count if independent_count else 1.0
    circular_reporting = amplification_ratio > 3.0
    return {
        "independent_count": independent_count,
        "total_count": n,
        "amplification_ratio": round(amplification_ratio, 2),
        "circular_reporting": circular_reporting,
        "clusters": clusters,
        "similarity_pairs": [p for p in similarity_pairs if p["similarity"] >= 0.3],
    }


# ═══════════════════════════════════════════════════════════════════════════════
# AI Text Detection — Statistical Signals
# ═══════════════════════════════════════════════════════════════════════════════

def _split_sentences(text: str) -> list[str]:
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    return [s.strip() for s in sentences if len(s.strip()) > 5]


def _split_paragraphs(text: str) -> list[str]:
    paragraphs = re.split(r"\n\s*\n|\n", text.strip())
    return [p.strip() for p in paragraphs if len(p.strip()) > 20]


def calculate_ai_text_statistics(text: str) -> dict:
    sentences = _split_sentences(text)
    paragraphs = _split_paragraphs(text)
    words = re.findall(r"[a-z]+", text.lower())
    total_words = len(words)
    result: dict = {
        "sentence_length_variance": 0.0, "sentence_length_score": 0,
        "type_token_ratio": 0.0, "ttr_score": 0,
        "paragraph_length_uniformity": 0.0, "paragraph_score": 0,
        "transition_word_density": 0.0, "transition_score": 0,
        "hedge_word_density": 0.0, "hedge_score": 0,
        "total_statistical_score": 0, "per_paragraph_stats": [],
    }
    if total_words < 20 or len(sentences) < 3:
        return result

    sentence_word_counts = [len(s.split()) for s in sentences]
    std_dev = statistics.stdev(sentence_word_counts) if len(sentence_word_counts) > 1 else 0.0
    result["sentence_length_variance"] = round(std_dev, 2)
    if std_dev < 4:
        result["sentence_length_score"] = 30
    elif std_dev < 8:
        result["sentence_length_score"] = 15

    unique_words = set(words)
    ttr = len(unique_words) / total_words if total_words else 0.0
    result["type_token_ratio"] = round(ttr, 4)
    if 0.38 <= ttr <= 0.52:
        result["ttr_score"] = 20

    if len(paragraphs) > 1:
        para_word_counts = [len(p.split()) for p in paragraphs]
        para_std = statistics.stdev(para_word_counts) if len(para_word_counts) > 1 else 0.0
        result["paragraph_length_uniformity"] = round(para_std, 2)
        if para_std < 15:
            result["paragraph_score"] = 15

    text_lower = text.lower()
    transition_count = sum(
        len(re.findall(r"\b" + re.escape(tw) + r"\b", text_lower))
        for tw in TRANSITION_WORDS
    )
    transition_density = (transition_count / total_words) * 100 if total_words else 0.0
    result["transition_word_density"] = round(transition_density, 2)
    if transition_density > 3:
        result["transition_score"] = 15

    hedge_count = sum(
        len(re.findall(r"\b" + re.escape(hw) + r"\b", text_lower))
        for hw in HEDGE_WORDS
    )
    hedge_density = (hedge_count / total_words) * 100 if total_words else 0.0
    result["hedge_word_density"] = round(hedge_density, 2)
    if hedge_density > 2:
        result["hedge_score"] = 10

    result["total_statistical_score"] = (
        result["sentence_length_score"] + result["ttr_score"]
        + result["paragraph_score"] + result["transition_score"]
        + result["hedge_score"]
    )

    for idx, para in enumerate(paragraphs):
        p_words = re.findall(r"[a-z]+", para.lower())
        p_total = len(p_words)
        p_unique = len(set(p_words))
        p_sentences = _split_sentences(para)
        p_sent_lens = [len(s.split()) for s in p_sentences]
        p_std = statistics.stdev(p_sent_lens) if len(p_sent_lens) > 1 else 0.0
        p_transition_count = sum(
            len(re.findall(r"\b" + re.escape(tw) + r"\b", para.lower()))
            for tw in TRANSITION_WORDS
        )
        p_transition_density = (p_transition_count / p_total * 100) if p_total else 0
        p_score = 0
        if p_std < 4:
            p_score += 30
        elif p_std < 8:
            p_score += 15
        p_ttr = p_unique / p_total if p_total else 0
        if 0.38 <= p_ttr <= 0.52:
            p_score += 20
        if p_transition_density > 3:
            p_score += 15
        result["per_paragraph_stats"].append({
            "paragraph_index": idx,
            "text_preview": para[:100] + "..." if len(para) > 100 else para,
            "word_count": p_total,
            "sentence_length_std": round(p_std, 2),
            "type_token_ratio": round(p_ttr, 4),
            "transition_density": round(p_transition_density, 2),
            "ai_score": min(p_score, 100),
        })
    return result


# ═══════════════════════════════════════════════════════════════════════════════
# Image Metadata Extraction
# ═══════════════════════════════════════════════════════════════════════════════

async def extract_image_metadata(image_url: str) -> dict:
    result: dict = {
        "has_exif": False, "camera": None, "software": None,
        "gps": False, "creation_date": None, "flags": [],
        "image_size": None, "format": None,
    }
    try:
        from PIL import Image
        from PIL.ExifTags import TAGS

        async with httpx.AsyncClient(timeout=15.0, verify=False) as client:
            resp = await client.get(image_url)
            resp.raise_for_status()

        img = Image.open(BytesIO(resp.content))
        result["image_size"] = f"{img.width}x{img.height}"
        result["format"] = img.format
        exif_data = img._getexif()
        if not exif_data:
            result["flags"].append("No EXIF data found")
            return result

        result["has_exif"] = True
        tag_dict: dict = {}
        for tag_id, value in exif_data.items():
            tag_name = TAGS.get(tag_id, str(tag_id))
            tag_dict[tag_name] = value

        make = tag_dict.get("Make", "")
        model_name = tag_dict.get("Model", "")
        if make or model_name:
            result["camera"] = f"{make} {model_name}".strip()
        else:
            result["flags"].append("No camera information")

        software = tag_dict.get("Software", "")
        if software:
            result["software"] = str(software)
            ai_tools = [
                "stable diffusion", "dall-e", "midjourney",
                "adobe firefly", "comfyui", "automatic1111",
            ]
            for tool in ai_tools:
                if tool in str(software).lower():
                    result["flags"].append(f"AI tool detected in software: {software}")

        gps_info = tag_dict.get("GPSInfo")
        if gps_info:
            result["gps"] = True
        else:
            result["flags"].append("No GPS coordinates")

        date_original = tag_dict.get("DateTimeOriginal") or tag_dict.get("DateTime")
        if date_original:
            result["creation_date"] = str(date_original)
        else:
            result["flags"].append("No creation date")

        date_modified = tag_dict.get("DateTime")
        date_original_val = tag_dict.get("DateTimeOriginal")
        if date_original_val and date_modified and str(date_original_val) != str(date_modified):
            result["flags"].append(
                f"Date inconsistency: created {date_original_val}, modified {date_modified}"
            )

    except ImportError:
        result["flags"].append("Pillow not available for EXIF analysis")
    except Exception as exc:
        result["flags"].append(f"Metadata extraction failed: {str(exc)[:100]}")
    return result


# ═══════════════════════════════════════════════════════════════════════════════
# Reverse Image Search
# ═══════════════════════════════════════════════════════════════════════════════

async def reverse_image_search(image_url: str) -> dict:
    result = {
        "found_online": False, "matches": [],
        "on_stock_sites": False, "verdict": "Not checked",
        "search_method": "none",
    }
    stock_domains = {
        "shutterstock.com", "gettyimages.com", "istockphoto.com",
        "stock.adobe.com", "unsplash.com", "pexels.com",
        "pixabay.com", "dreamstime.com", "123rf.com",
        "depositphotos.com", "alamy.com", "flickr.com",
    }
    if SERPAPI_KEY:
        try:
            params = {
                "engine": "google_lens", "url": image_url,
                "api_key": SERPAPI_KEY,
            }
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.get("https://serpapi.com/search.json", params=params)
                resp.raise_for_status()
                data = resp.json()
            visual_matches = data.get("visual_matches", [])
            if visual_matches:
                result["found_online"] = True
                result["search_method"] = "google_lens"
                for match in visual_matches[:8]:
                    match_url = match.get("link", "")
                    match_domain = extract_domain(match_url)
                    result["matches"].append({
                        "url": match_url, "title": match.get("title", ""),
                        "source": match.get("source", ""), "domain": match_domain,
                    })
                    if match_domain in stock_domains:
                        result["on_stock_sites"] = True
            if result["on_stock_sites"]:
                result["verdict"] = "Found on stock photo sites — likely real photograph"
            elif result["found_online"] and len(result["matches"]) > 3:
                result["verdict"] = "Found on multiple sites — likely real image"
            elif result["found_online"]:
                result["verdict"] = "Found online but limited matches"
            else:
                result["verdict"] = "Not found elsewhere — could be AI-generated"
            return result
        except Exception as exc:
            print(f"[ReverseImage] SerpAPI failed: {exc}")

    try:
        parsed = urlparse(image_url)
        filename = parsed.path.split("/")[-1] if parsed.path else ""
        if filename and len(filename) > 5:
            name_parts = filename.rsplit(".", 1)[0]
            clean_name = re.sub(r"^[a-f0-9]{8,}-", "", name_parts)
            clean_name = re.sub(r"[-_]", " ", clean_name).strip()
            if len(clean_name) > 5:
                search_results = await search_duckduckgo(
                    f'"{clean_name}" image photo', max_results=5
                )
                if search_results:
                    result["found_online"] = True
                    result["search_method"] = "filename_search"
                    for sr in search_results:
                        sr_domain = extract_domain(sr.get("url", ""))
                        result["matches"].append({
                            "url": sr.get("url", ""), "title": sr.get("title", ""),
                            "source": sr_domain, "domain": sr_domain,
                        })
                        if sr_domain in stock_domains:
                            result["on_stock_sites"] = True
        if result["on_stock_sites"]:
            result["verdict"] = "Filename found on stock photo sites — likely real"
        elif result["found_online"]:
            result["verdict"] = "Filename found online — possibly real"
        else:
            result["verdict"] = "Not found elsewhere online — suspicious"
            result["search_method"] = "filename_search_no_results"
    except Exception as exc:
        result["verdict"] = f"Reverse search failed: {str(exc)[:60]}"
        result["search_method"] = "failed"
    return result


async def download_image_bytes(image_url: str) -> Optional[bytes]:
    try:
        async with httpx.AsyncClient(timeout=15.0, verify=False) as client:
            resp = await client.get(image_url)
            resp.raise_for_status()
            content_type = resp.headers.get("content-type", "")
            if "image" not in content_type and not image_url.lower().endswith(
                (".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp")
            ):
                return None
            if len(resp.content) < 1000:
                return None
            return resp.content
    except Exception:
        return None


# ═══════════════════════════════════════════════════════════════════════════════
# WHOIS Lookup
# ═══════════════════════════════════════════════════════════════════════════════

async def whois_lookup(domain: str) -> dict:
    result: dict = {
        "domain_age_days": None, "registrar": None, "owner": None,
        "whois_hidden": False, "creation_date": None, "expiration_date": None,
    }
    try:
        import whois
        loop = asyncio.get_event_loop()
        w = await loop.run_in_executor(None, whois.whois, domain)
        if w.creation_date:
            creation = w.creation_date
            if isinstance(creation, list):
                creation = creation[0]
            result["creation_date"] = str(creation)
            if isinstance(creation, datetime):
                result["domain_age_days"] = (datetime.now() - creation).days
        if w.expiration_date:
            exp = w.expiration_date
            if isinstance(exp, list):
                exp = exp[0]
            result["expiration_date"] = str(exp)
        result["registrar"] = w.registrar if w.registrar else None
        org = w.org or ""
        name = w.name or ""
        privacy_indicators = [
            "privacy", "protected", "redacted", "proxy", "whoisguard",
            "domains by proxy", "contact privacy", "withheld",
        ]
        text_to_check = f"{org} {name}".lower()
        if any(ind in text_to_check for ind in privacy_indicators):
            result["whois_hidden"] = True
            result["owner"] = "Privacy Protected"
        else:
            result["owner"] = org or name or None
            if not result["owner"]:
                result["whois_hidden"] = True
    except Exception as exc:
        result["whois_hidden"] = True
        result["owner"] = f"WHOIS lookup failed: {str(exc)[:80]}"
    return result


# ═══════════════════════════════════════════════════════════════════════════════
# Domain Impersonation Check
# ═══════════════════════════════════════════════════════════════════════════════

def check_domain_impersonation(domain: str) -> Optional[str]:
    domain = domain.lower().replace("www.", "")
    if domain in KNOWN_LEGITIMATE_DOMAINS:
        return None
    try:
        from Levenshtein import distance as levenshtein_distance
    except ImportError:
        levenshtein_distance = None
    best_match: Optional[str] = None
    best_score = float("inf")
    for legit in KNOWN_LEGITIMATE_DOMAINS:
        legit_base = legit.split(".")[0]
        if len(legit_base) > 4 and legit_base in domain and domain != legit:
            return legit
        if levenshtein_distance is not None:
            dist = levenshtein_distance(domain, legit)
            if dist < best_score and dist > 0:
                best_score = dist
                best_match = legit
    if best_match and best_score < 5:
        return best_match
    return None


# ═══════════════════════════════════════════════════════════════════════════════
# Text Diff Generation
# ═══════════════════════════════════════════════════════════════════════════════

def generate_text_diff(original: str, corrected: str) -> list[dict]:
    if not original or not corrected:
        result = []
        if original:
            result.append({"type": "removed", "text": original})
        if corrected:
            result.append({"type": "added", "text": corrected})
        return result if result else [{"type": "unchanged", "text": ""}]
    if original.strip() == corrected.strip():
        return [{"type": "unchanged", "text": original}]
    orig_words = original.split()
    corr_words = corrected.split()
    m, n = len(orig_words), len(corr_words)
    if m * n > 500000:
        return _simple_diff(original, corrected)
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            if orig_words[i - 1].lower() == corr_words[j - 1].lower():
                dp[i][j] = dp[i - 1][j - 1] + 1
            else:
                dp[i][j] = max(dp[i - 1][j], dp[i][j - 1])
    reverse_segments: list[dict] = []
    i, j = m, n
    while i > 0 or j > 0:
        if i > 0 and j > 0 and orig_words[i - 1].lower() == corr_words[j - 1].lower():
            reverse_segments.append({"type": "unchanged", "text": orig_words[i - 1]})
            i -= 1
            j -= 1
        elif j > 0 and (i == 0 or dp[i][j - 1] >= dp[i - 1][j]):
            reverse_segments.append({"type": "added", "text": corr_words[j - 1]})
            j -= 1
        elif i > 0:
            reverse_segments.append({"type": "removed", "text": orig_words[i - 1]})
            i -= 1
    reverse_segments.reverse()
    merged: list[dict] = []
    for seg in reverse_segments:
        if merged and merged[-1]["type"] == seg["type"]:
            merged[-1]["text"] += " " + seg["text"]
        else:
            merged.append({"type": seg["type"], "text": seg["text"]})
    merged = [s for s in merged if s["text"].strip()]
    return merged if merged else [{"type": "unchanged", "text": original}]


def _simple_diff(original: str, corrected: str) -> list[dict]:
    orig_sentences = re.split(r"(?<=[.!?])\s+", original.strip())
    corr_sentences = re.split(r"(?<=[.!?])\s+", corrected.strip())
    orig_set = set(s.strip().lower() for s in orig_sentences)
    corr_set = set(s.strip().lower() for s in corr_sentences)
    result: list[dict] = []
    for s in orig_sentences:
        if s.strip().lower() in corr_set:
            result.append({"type": "unchanged", "text": s})
        else:
            result.append({"type": "removed", "text": s})
    for s in corr_sentences:
        if s.strip().lower() not in orig_set:
            result.append({"type": "added", "text": s})
    return result if result else [{"type": "unchanged", "text": original}]


# ═══════════════════════════════════════════════════════════════════════════════
# Temporal Marker Detection
# ═══════════════════════════════════════════════════════════════════════════════

_EXPLICIT_DATE_PATTERNS = [
    re.compile(r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s*\d{4}\b", re.IGNORECASE),
    re.compile(r"\b\d{1,2}(?:st|nd|rd|th)?\s+(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\.?,?\s*\d{4}\b", re.IGNORECASE),
    re.compile(r"\b(?:in|since|from|by|during|after|before|until)\s+(?:19|20)\d{2}\b", re.IGNORECASE),
    re.compile(r"\bQ[1-4]\s+(?:of\s+)?(?:19|20)\d{2}\b", re.IGNORECASE),
    re.compile(r"\bFY\s*(?:19|20)\d{2}\b", re.IGNORECASE),
    re.compile(r"\b(?:last|previous|past|this|next|current)\s+(?:year|month|quarter|week|decade|century)\b", re.IGNORECASE),
    re.compile(r"\b(?:19|20)\d{2}[-/]\d{1,2}[-/]\d{1,2}\b"),
    re.compile(r"\b\d{1,2}[-/]\d{1,2}[-/](?:19|20)\d{2}\b"),
    re.compile(r"\b(?:19|20)\d{2}\b"),
]
_IMPLICIT_TIME_PATTERNS = [
    re.compile(r"\b(?:currently|now|today|presently|at\s+present|as\s+of\s+now)\b", re.IGNORECASE),
    re.compile(r"\b(?:recently|lately|just|newly|freshly)\b", re.IGNORECASE),
    re.compile(r"\b(?:upcoming|soon|imminent|forthcoming|about\s+to)\b", re.IGNORECASE),
    re.compile(r"\b(?:latest|newest|most\s+recent|up-to-date|current)\b", re.IGNORECASE),
]
_ROLE_PATTERNS = [
    re.compile(r"\b(?:CEO|CFO|CTO|COO|CIO|CMO|President|Chairman|Chairwoman|Director|Minister|Secretary|Governor|Mayor)\s+of\b", re.IGNORECASE),
    re.compile(r"\b(?:is|serves\s+as|acts\s+as|was\s+appointed)\s+(?:the\s+)?(?:CEO|CFO|CTO|COO|CIO|CMO|President|Chairman|Director|Head|Leader|Chief)\b", re.IGNORECASE),
    re.compile(r"\b(?:leads?|heads?|runs?|manages?|oversees?)\s+(?:the\s+)?(?:company|organization|department|team|division)\b", re.IGNORECASE),
]
_RECORD_PATTERNS = [
    re.compile(r"\b(?:the\s+)?(?:largest|smallest|biggest|highest|lowest|fastest|slowest|richest|poorest|most|least|first|last|best|worst|top|leading|dominant)\b", re.IGNORECASE),
    re.compile(r"\b(?:record|all-time|unprecedented|historic|never\s+before)\b", re.IGNORECASE),
    re.compile(r"\b(?:number\s+one|#\s*1|No\.\s*1|ranks?\s+first)\b", re.IGNORECASE),
]
_HALF_LIFE_MAP: dict[str, str] = {
    "executive_position": "~2-4 years", "political_position": "~2-6 years",
    "quarterly_financial": "~3 months", "annual_economic": "~1 year",
    "technology_specs": "~6 months to 2 years", "sports_record": "~1-10 years",
    "scientific_consensus": "~10+ years", "mathematical_fact": "infinite",
    "population_data": "~1-5 years", "market_data": "~1 day to 1 week",
    "ranking": "~3-12 months", "default": "~1-3 years",
}


def detect_temporal_markers(text: str) -> dict:
    markers_found: list[dict] = []
    has_explicit_date = has_implicit_time = has_roles = has_records = False
    for pattern in _EXPLICIT_DATE_PATTERNS:
        for match in pattern.finditer(text):
            has_explicit_date = True
            markers_found.append({"type": "explicit_date", "text": match.group().strip(), "start": match.start(), "end": match.end()})
    for pattern in _IMPLICIT_TIME_PATTERNS:
        for match in pattern.finditer(text):
            has_implicit_time = True
            markers_found.append({"type": "implicit_time", "text": match.group().strip(), "start": match.start(), "end": match.end()})
    for pattern in _ROLE_PATTERNS:
        for match in pattern.finditer(text):
            has_roles = True
            markers_found.append({"type": "role_position", "text": match.group().strip(), "start": match.start(), "end": match.end()})
    for pattern in _RECORD_PATTERNS:
        for match in pattern.finditer(text):
            has_records = True
            markers_found.append({"type": "record_ranking", "text": match.group().strip(), "start": match.start(), "end": match.end()})
    is_temporal = has_explicit_date or has_implicit_time or has_roles or has_records
    category = "default"
    if has_roles:
        text_lower = text.lower()
        if any(w in text_lower for w in ["minister", "president", "governor", "mayor", "senator", "secretary"]):
            category = "political_position"
        else:
            category = "executive_position"
    elif has_records:
        category = "ranking"
    elif has_explicit_date:
        text_lower = text.lower()
        if any(w in text_lower for w in ["quarter", "q1", "q2", "q3", "q4"]):
            category = "quarterly_financial"
        elif any(w in text_lower for w in ["gdp", "inflation", "unemployment", "revenue", "profit", "growth"]):
            category = "annual_economic"
        elif any(w in text_lower for w in ["population", "census", "demographic"]):
            category = "population_data"
        elif any(w in text_lower for w in ["market", "stock", "share price", "trading"]):
            category = "market_data"
        elif any(w in text_lower for w in ["technology", "software", "hardware", "processor", "chip"]):
            category = "technology_specs"
    seen_positions: set[int] = set()
    unique_markers: list[dict] = []
    for m in markers_found:
        if m["start"] not in seen_positions:
            seen_positions.add(m["start"])
            unique_markers.append(m)
    return {
        "is_temporal": is_temporal, "has_explicit_date": has_explicit_date,
        "has_implicit_time": has_implicit_time, "has_roles": has_roles,
        "has_records": has_records, "markers_found": unique_markers,
        "category": category,
        "estimated_half_life": _HALF_LIFE_MAP.get(category, _HALF_LIFE_MAP["default"]),
    }


def calculate_freshness_score(temporal_text: str) -> float:
    if not temporal_text:
        return 0.5
    now = datetime.now()
    text_lower = temporal_text.lower().strip()
    year_match = re.search(r"\b(20\d{2})\b", text_lower)
    extracted_year = int(year_match.group(1)) if year_match else None
    quarter_match = re.search(r"q([1-4])", text_lower)
    extracted_quarter = int(quarter_match.group(1)) if quarter_match else None
    month_names = {
        "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
        "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
        "jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8,
        "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
    }
    extracted_month = None
    for name, num in month_names.items():
        if name in text_lower:
            extracted_month = num
            break
    if "last month" in text_lower or "past month" in text_lower:
        age_days = 30
    elif "last quarter" in text_lower or "past quarter" in text_lower:
        age_days = 90
    elif "last year" in text_lower or "past year" in text_lower:
        age_days = 365
    elif any(x in text_lower for x in ["this year", "current year", "this month", "current month", "currently", "now", "today"]):
        age_days = 0
    elif "recently" in text_lower or "lately" in text_lower:
        age_days = 30
    elif extracted_year:
        if extracted_month:
            try:
                ref_date = datetime(extracted_year, extracted_month, 15)
            except ValueError:
                ref_date = datetime(extracted_year, 1, 1)
        elif extracted_quarter:
            quarter_month = {1: 2, 2: 5, 3: 8, 4: 11}
            ref_date = datetime(extracted_year, quarter_month[extracted_quarter], 15)
        else:
            ref_date = datetime(extracted_year, 7, 1)
        age_days = max(0, (now - ref_date).days)
    else:
        return 0.5
    if age_days <= 30: return 1.0
    elif age_days <= 90: return 0.85
    elif age_days <= 180: return 0.7
    elif age_days <= 365: return 0.5
    elif age_days <= 730: return 0.3
    elif age_days <= 1095: return 0.15
    else: return 0.05


def calculate_weighted_consensus(source_evidences: list[dict]) -> dict:
    if not source_evidences:
        return {
            "support_pct": 0.0, "contradict_pct": 0.0, "neutral_pct": 100.0,
            "weighted_support": 0.0, "weighted_contradict": 0.0, "weighted_support_pct": 0.0,
            "consensus_level": "No sources", "independent_sources_used": 0, "agreement_strength": 0.0,
        }
    total = len(source_evidences)
    support_count = contradict_count = neutral_count = 0
    weighted_support = weighted_contradict = weighted_neutral = 0.0
    independent_count = 0
    for src in source_evidences:
        stance = src.get("stance", "neutral").lower()
        authority = src.get("authority_score", 0.35)
        if src.get("is_independent", True):
            independent_count += 1
        if stance == "supports":
            support_count += 1; weighted_support += authority
        elif stance == "contradicts":
            contradict_count += 1; weighted_contradict += authority
        else:
            neutral_count += 1; weighted_neutral += authority
    support_pct = (support_count / total) * 100
    contradict_pct = (contradict_count / total) * 100
    neutral_pct = (neutral_count / total) * 100
    total_weight = weighted_support + weighted_contradict + weighted_neutral
    weighted_support_pct = (weighted_support / total_weight * 100) if total_weight > 0 else 0
    if weighted_support_pct > 90: consensus_level = "Universal agreement"
    elif weighted_support_pct > 70: consensus_level = "Strong agreement"
    elif weighted_support_pct > 50: consensus_level = "Moderate agreement"
    elif weighted_support_pct > 30: consensus_level = "Disputed"
    elif weighted_support_pct > 10: consensus_level = "Mostly contradicted"
    else: consensus_level = "Universally contradicted"
    max_stance = max(support_count, contradict_count, neutral_count)
    agreement_strength = max_stance / total if total > 1 else 0.5
    return {
        "support_pct": round(support_pct, 1), "contradict_pct": round(contradict_pct, 1),
        "neutral_pct": round(neutral_pct, 1), "weighted_support": round(weighted_support, 3),
        "weighted_contradict": round(weighted_contradict, 3),
        "weighted_support_pct": round(weighted_support_pct, 1),
        "consensus_level": consensus_level, "independent_sources_used": independent_count,
        "agreement_strength": round(agreement_strength, 3),
    }


# ═══════════════════════════════════════════════════════════════════════════════
# PHASE 4: Publisher Forensics — Full Site Analysis
# ═══════════════════════════════════════════════════════════════════════════════

async def scrape_publisher_profile(domain: str) -> dict:
    """
    Deep scrape a publisher's website to build a forensic profile.
    Checks: about page, contact page, team page, article volume,
    author bylines, ad density, and structural red flags.
    
    Returns dict with all forensic signals and red flags.
    """
    base_url = f"https://{domain}"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
    }

    profile = {
        "has_about_page": False,
        "has_contact_page": False,
        "has_team_page": False,
        "about_page_content": "",
        "contact_info_found": [],
        "team_members_found": 0,
        "articles_estimated": 0,
        "articles_per_day": None,
        "has_author_bylines": False,
        "byline_ratio": 0.0,
        "ad_density_score": 0,
        "red_flags": [],
        "red_flag_severity": 0,
        "ssl_valid": False,
        "homepage_word_count": 0,
    }

    async def _fetch(url: str) -> Optional[BeautifulSoup]:
        try:
            async with httpx.AsyncClient(timeout=12.0, verify=False, follow_redirects=True) as client:
                resp = await client.get(url, headers=headers)
                if resp.status_code == 200:
                    return BeautifulSoup(resp.text, "lxml")
        except Exception:
            pass
        return None

    # ── Check SSL ────────────────────────────────────────────────────────
    try:
        async with httpx.AsyncClient(timeout=8.0, verify=True, follow_redirects=True) as client:
            resp = await client.get(base_url)
            profile["ssl_valid"] = True
    except Exception:
        profile["ssl_valid"] = False

    # ── Scrape homepage ──────────────────────────────────────────────────
    homepage = await _fetch(base_url)
    if homepage:
        body = homepage.find("body")
        if body:
            text = body.get_text(separator=" ", strip=True)
            profile["homepage_word_count"] = len(text.split())

        # Check ad density on homepage
        profile["ad_density_score"] = _calculate_ad_density(homepage)
        if profile["ad_density_score"] > 60:
            profile["red_flags"].append("Excessive ads/popups on homepage")
            profile["red_flag_severity"] += 5

    # ── Check About page ─────────────────────────────────────────────────
    about_paths = ["/about", "/about-us", "/about.html", "/who-we-are", "/our-story"]
    for path in about_paths:
        soup = await _fetch(base_url + path)
        if soup:
            profile["has_about_page"] = True
            body = soup.find("body")
            if body:
                profile["about_page_content"] = body.get_text(separator=" ", strip=True)[:1000]
            break

    if not profile["has_about_page"]:
        # Try finding about link on homepage
        if homepage:
            about_link = homepage.find("a", href=re.compile(r"about", re.I))
            if about_link and about_link.get("href"):
                href = about_link["href"]
                if not href.startswith("http"):
                    href = urljoin(base_url, href)
                soup = await _fetch(href)
                if soup:
                    profile["has_about_page"] = True
                    body = soup.find("body")
                    if body:
                        profile["about_page_content"] = body.get_text(separator=" ", strip=True)[:1000]

    if not profile["has_about_page"]:
        profile["red_flags"].append("No about/about-us page found")
        profile["red_flag_severity"] += 10

    # ── Check Contact page ───────────────────────────────────────────────
    contact_paths = ["/contact", "/contact-us", "/contact.html", "/reach-us"]
    for path in contact_paths:
        soup = await _fetch(base_url + path)
        if soup:
            profile["has_contact_page"] = True
            body_text = soup.get_text(separator=" ", strip=True).lower() if soup else ""
            # Look for email addresses
            emails = re.findall(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", body_text)
            if emails:
                profile["contact_info_found"].extend(emails[:5])
            # Look for phone numbers
            phones = re.findall(r"[\+]?[(]?[0-9]{1,4}[)]?[-\s\./0-9]{7,15}", body_text)
            if phones:
                profile["contact_info_found"].extend([p.strip() for p in phones[:3]])
            # Look for physical address indicators
            if any(w in body_text for w in ["street", "avenue", "blvd", "suite", "floor", "zip", "postal"]):
                profile["contact_info_found"].append("[Physical address detected]")
            break

    if not profile["has_contact_page"]:
        if homepage:
            contact_link = homepage.find("a", href=re.compile(r"contact", re.I))
            if contact_link and contact_link.get("href"):
                href = contact_link["href"]
                if not href.startswith("http"):
                    href = urljoin(base_url, href)
                soup = await _fetch(href)
                if soup:
                    profile["has_contact_page"] = True

    if not profile["has_contact_page"]:
        profile["red_flags"].append("No contact page found")
        profile["red_flag_severity"] += 10

    # ── Check Team page ──────────────────────────────────────────────────
    team_paths = ["/team", "/our-team", "/staff", "/editors", "/authors", "/contributors"]
    for path in team_paths:
        soup = await _fetch(base_url + path)
        if soup:
            profile["has_team_page"] = True
            # Count team member cards/items
            team_items = soup.find_all(class_=re.compile(r"team|member|staff|author|person|card", re.I))
            if team_items:
                profile["team_members_found"] = len(team_items)
            else:
                # Count h3/h4 tags as possible team member names
                headings = soup.find_all(["h3", "h4"])
                profile["team_members_found"] = len(headings)
            break

    # ── Estimate article count (from sitemap or homepage) ────────────────
    article_count, articles_per_day = await _estimate_article_volume(base_url, homepage, headers)
    profile["articles_estimated"] = article_count
    profile["articles_per_day"] = articles_per_day

    if articles_per_day is not None and articles_per_day > 50:
        profile["red_flags"].append(f"Very high article volume ({articles_per_day:.0f}/day) — possible content farm")
        profile["red_flag_severity"] += 15

    # ── Check for author bylines ─────────────────────────────────────────
    byline_result = await _check_author_bylines(base_url, homepage, headers)
    profile["has_author_bylines"] = byline_result["has_bylines"]
    profile["byline_ratio"] = byline_result["ratio"]

    if not byline_result["has_bylines"]:
        profile["red_flags"].append("No author bylines found on articles")
        profile["red_flag_severity"] += 10

    return profile


def _calculate_ad_density(soup: BeautifulSoup) -> int:
    """
    Calculate ad density score (0-100) from parsed HTML.
    Looks for common ad patterns: iframes, ad classes, ad scripts.
    """
    if not soup:
        return 0

    score = 0
    html_text = str(soup)

    # Count ad-related iframes
    iframes = soup.find_all("iframe")
    ad_iframes = [
        f for f in iframes
        if any(ad in str(f.get("src", "")).lower()
               for ad in ["ad", "doubleclick", "adsense", "googlesyndication",
                          "taboola", "outbrain", "revcontent", "mgid"])
    ]
    score += min(30, len(ad_iframes) * 10)

    # Count ad-related class names
    ad_elements = soup.find_all(
        class_=re.compile(
            r"ad-|ads-|advert|sponsored|promo|banner-ad|display-ad|"
            r"google-ad|adsense|taboola|outbrain|native-ad",
            re.IGNORECASE
        )
    )
    score += min(30, len(ad_elements) * 5)

    # Count popup/overlay indicators
    popup_indicators = soup.find_all(
        class_=re.compile(r"popup|overlay|modal|interstitial|lightbox", re.IGNORECASE)
    )
    score += min(20, len(popup_indicators) * 10)

    # Check for ad networks in scripts
    scripts = soup.find_all("script", src=True)
    ad_scripts = [
        s for s in scripts
        if any(ad in str(s.get("src", "")).lower()
               for ad in ["googlesyndication", "doubleclick", "adsense",
                          "taboola", "outbrain", "revcontent", "amazon-adsystem"])
    ]
    score += min(20, len(ad_scripts) * 7)

    return min(100, score)


async def _estimate_article_volume(
    base_url: str,
    homepage: Optional[BeautifulSoup],
    headers: dict,
) -> tuple[int, Optional[float]]:
    """
    Estimate article count and publishing rate.
    Tries: sitemap.xml, RSS feeds, homepage article count.
    Returns (estimated_count, articles_per_day or None).
    """
    article_count = 0
    articles_per_day = None

    # Method 1: Try sitemap.xml
    try:
        async with httpx.AsyncClient(timeout=10.0, verify=False) as client:
            resp = await client.get(f"{base_url}/sitemap.xml", headers=headers)
            if resp.status_code == 200:
                sitemap_text = resp.text
                # Count <url> or <loc> entries
                url_count = len(re.findall(r"<loc>", sitemap_text, re.IGNORECASE))
                if url_count > 0:
                    article_count = url_count

                    # Try to find dates in sitemap for rate calculation
                    dates = re.findall(r"<lastmod>(\d{4}-\d{2}-\d{2})", sitemap_text)
                    if len(dates) >= 2:
                        dates.sort()
                        try:
                            oldest = datetime.strptime(dates[0], "%Y-%m-%d")
                            newest = datetime.strptime(dates[-1], "%Y-%m-%d")
                            days_span = max(1, (newest - oldest).days)
                            articles_per_day = round(url_count / days_span, 1)
                        except ValueError:
                            pass
    except Exception:
        pass

    # Method 2: Try sitemap index
    if article_count == 0:
        try:
            async with httpx.AsyncClient(timeout=10.0, verify=False) as client:
                resp = await client.get(f"{base_url}/sitemap_index.xml", headers=headers)
                if resp.status_code == 200:
                    sub_sitemaps = re.findall(r"<loc>(.*?)</loc>", resp.text)
                    article_count = len(sub_sitemaps) * 500  # Rough estimate
        except Exception:
            pass

    # Method 3: Try RSS feed
    if article_count == 0:
        rss_paths = ["/feed", "/rss", "/feed.xml", "/rss.xml", "/atom.xml"]
        for path in rss_paths:
            try:
                async with httpx.AsyncClient(timeout=8.0, verify=False) as client:
                    resp = await client.get(base_url + path, headers=headers)
                    if resp.status_code == 200 and ("<rss" in resp.text or "<feed" in resp.text):
                        items = len(re.findall(r"<item>|<entry>", resp.text, re.IGNORECASE))
                        if items > 0:
                            article_count = items
                            # RSS usually shows last 10-50 articles
                            dates = re.findall(r"<pubDate>(.*?)</pubDate>", resp.text)
                            if len(dates) >= 2:
                                try:
                                    from email.utils import parsedate_to_datetime
                                    first = parsedate_to_datetime(dates[0])
                                    last = parsedate_to_datetime(dates[-1])
                                    days_span = max(1, abs((first - last).days))
                                    articles_per_day = round(items / days_span, 1)
                                except Exception:
                                    pass
                        break
            except Exception:
                continue

    # Method 4: Count articles on homepage
    if article_count == 0 and homepage:
        articles = homepage.find_all("article")
        if not articles:
            articles = homepage.find_all(class_=re.compile(r"post|article|story|entry", re.IGNORECASE))
        if articles:
            article_count = len(articles)

    return article_count, articles_per_day


async def _check_author_bylines(
    base_url: str,
    homepage: Optional[BeautifulSoup],
    headers: dict,
) -> dict:
    """
    Check if articles on the site have author bylines.
    Returns {has_bylines: bool, ratio: float, authors_found: list}.
    """
    result = {"has_bylines": False, "ratio": 0.0, "authors_found": []}

    # Collect article links from homepage
    article_urls: list[str] = []
    if homepage:
        for link in homepage.find_all("a", href=True):
            href = link["href"]
            if not href.startswith("http"):
                href = urljoin(base_url, href)
            # Heuristic: article URLs usually have dates or slug patterns
            if re.search(r"/\d{4}/|/\d{2}/|/article|/post|/story|/news", href):
                if href not in article_urls and extract_domain(href) == extract_domain(base_url):
                    article_urls.append(href)
        article_urls = article_urls[:5]  # Sample 5 articles

    if not article_urls:
        return result

    byline_count = 0
    authors: list[str] = []

    for url in article_urls:
        try:
            async with httpx.AsyncClient(timeout=8.0, verify=False, follow_redirects=True) as client:
                resp = await client.get(url, headers=headers)
                if resp.status_code != 200:
                    continue
            soup = BeautifulSoup(resp.text, "lxml")

            # Check for author meta tag
            author_meta = (
                soup.find("meta", attrs={"name": "author"})
                or soup.find("meta", property="article:author")
            )
            if author_meta and author_meta.get("content"):
                byline_count += 1
                authors.append(author_meta["content"].strip())
                continue

            # Check for byline class
            byline = soup.find(class_=re.compile(r"author|byline|writer|contributor", re.IGNORECASE))
            if byline:
                author_text = byline.get_text(strip=True)
                if len(author_text) > 2 and len(author_text) < 100:
                    byline_count += 1
                    authors.append(author_text)
                    continue

            # Check for rel="author"
            author_link = soup.find("a", rel="author")
            if author_link:
                byline_count += 1
                authors.append(author_link.get_text(strip=True))
                continue

        except Exception:
            continue

    checked = len(article_urls)
    if checked > 0:
        result["ratio"] = round(byline_count / checked, 2)
        result["has_bylines"] = result["ratio"] >= 0.5
        result["authors_found"] = list(set(authors))[:10]

    return result


# ═══════════════════════════════════════════════════════════════════════════════
# PHASE 4: Fetch article texts for copy-paste network
# ═══════════════════════════════════════════════════════════════════════════════

async def fetch_article_texts(urls: list[str], max_articles: int = 8) -> list[dict]:
    """
    Fetch text content from multiple article URLs for copy-paste detection.
    Returns list of {url, title, text} dicts.
    """
    results: list[dict] = []
    sem = asyncio.Semaphore(4)

    async def _fetch_one(url: str) -> Optional[dict]:
        async with sem:
            try:
                scraped = await scrape_url(url)
                text = scraped.get("text", "")
                if len(text) > 100:
                    return {
                        "url": url,
                        "title": scraped.get("title", ""),
                        "text": text[:2000],
                    }
            except Exception:
                pass
            return None

    tasks = [_fetch_one(u) for u in urls[:max_articles]]
    fetched = await asyncio.gather(*tasks, return_exceptions=True)

    for item in fetched:
        if isinstance(item, dict) and item is not None:
            results.append(item)

    return results


# ═══════════════════════════════════════════════════════════════════════════════
# PHASE 4: Build copy-paste network from fetched articles
# ═══════════════════════════════════════════════════════════════════════════════

def build_copy_paste_network(articles: list[dict]) -> dict:
    """
    Build a copy-paste detection network from article texts.
    Calculates pairwise similarity and identifies copies.
    
    Returns:
        {articles, similarity_pairs, independent_count, total_count,
         amplification_ratio, circular_reporting, copy_chains}
    """
    n = len(articles)
    if n < 2:
        return {
            "articles": articles,
            "similarity_pairs": [],
            "independent_count": n,
            "total_count": n,
            "amplification_ratio": 1.0,
            "circular_reporting": False,
            "copy_chains": [],
        }

    similarity_pairs: list[dict] = []
    copy_pairs: list[dict] = []

    for i in range(n):
        for j in range(i + 1, n):
            sim = calculate_text_similarity(
                articles[i].get("text", ""),
                articles[j].get("text", ""),
            )
            pair = {
                "source_a": articles[i].get("url", ""),
                "source_a_title": articles[i].get("title", ""),
                "source_b": articles[j].get("url", ""),
                "source_b_title": articles[j].get("title", ""),
                "similarity": round(sim, 3),
                "likely_copy": sim > 0.6,
            }
            similarity_pairs.append(pair)
            if sim > 0.6:
                copy_pairs.append(pair)

    # Build clusters using union-find
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    for pair in copy_pairs:
        idx_a = next((i for i, a in enumerate(articles) if a.get("url") == pair["source_a"]), None)
        idx_b = next((i for i, a in enumerate(articles) if a.get("url") == pair["source_b"]), None)
        if idx_a is not None and idx_b is not None:
            union(idx_a, idx_b)

    cluster_map: dict[int, list[int]] = {}
    for idx in range(n):
        root = find(idx)
        cluster_map.setdefault(root, []).append(idx)

    clusters = list(cluster_map.values())
    independent_count = len(clusters)
    amplification_ratio = n / independent_count if independent_count else 1.0

    # Build copy chains (ordered by most similar)
    copy_chains: list[dict] = []
    for cluster in clusters:
        if len(cluster) > 1:
            chain_articles = [articles[i].get("url", "") for i in cluster]
            chain_titles = [articles[i].get("title", "") for i in cluster]
            copy_chains.append({
                "urls": chain_articles,
                "titles": chain_titles,
                "size": len(cluster),
            })

    return {
        "articles": [{"url": a.get("url", ""), "title": a.get("title", "")} for a in articles],
        "similarity_pairs": [p for p in similarity_pairs if p["similarity"] > 0.3],
        "independent_count": independent_count,
        "total_count": n,
        "amplification_ratio": round(amplification_ratio, 2),
        "circular_reporting": amplification_ratio > 3.0,
        "copy_chains": copy_chains,
    }

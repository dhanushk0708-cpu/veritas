"""
VERITAS Configuration
"""

import os
from dotenv import load_dotenv

load_dotenv()

# ── API Keys ──────────────────────────────────────────────────────────────────
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "")
SERPAPI_KEY = os.getenv("SERPAPI_KEY", "")

# ── Model Configuration ──────────────────────────────────────────────────────
MODEL_NAME = "gemini-2.0-flash"

# ── Source Authority Database ─────────────────────────────────────────────────
SOURCE_AUTHORITY: dict[str, float] = {
    # Major news agencies
    "reuters.com": 0.95, "apnews.com": 0.95, "afp.com": 0.93,
    "bbc.com": 0.90, "bbc.co.uk": 0.90,
    "nytimes.com": 0.88, "theguardian.com": 0.87,
    "washingtonpost.com": 0.86, "economist.com": 0.88,
    "wsj.com": 0.87, "ft.com": 0.88,
    # Scientific sources
    "nature.com": 0.95, "science.org": 0.95,
    "who.int": 0.93, "worldbank.org": 0.92, "imf.org": 0.92, "un.org": 0.91,
    "cdc.gov": 0.93, "nih.gov": 0.93, "nasa.gov": 0.95,
    "pubmed.ncbi.nlm.nih.gov": 0.94, "nejm.org": 0.95,
    "thelancet.com": 0.94, "bmj.com": 0.93,
    # TV news
    "cnn.com": 0.78, "nbcnews.com": 0.78, "abcnews.go.com": 0.78,
    "cbsnews.com": 0.78, "npr.org": 0.85, "pbs.org": 0.85,
    "aljazeera.com": 0.80, "dw.com": 0.82, "france24.com": 0.82,
    "bloomberg.com": 0.86, "cnbc.com": 0.78,
    "politico.com": 0.80, "theatlantic.com": 0.82,
    # Fact checkers
    "snopes.com": 0.85, "factcheck.org": 0.88, "politifact.com": 0.86,
    # Tech/business
    "forbes.com": 0.72, "wired.com": 0.75, "arstechnica.com": 0.78,
    "scientificamerican.com": 0.88, "nationalgeographic.com": 0.85,
    # Reference
    "wikipedia.org": 0.55, "en.wikipedia.org": 0.55, "britannica.com": 0.80,
    "investopedia.com": 0.65, "statista.com": 0.68,
    "techcrunch.com": 0.70, "theverge.com": 0.70,
    "vox.com": 0.65, "axios.com": 0.72,
    # Lower quality
    "huffpost.com": 0.58, "dailymail.co.uk": 0.40, "nypost.com": 0.45,
    "foxnews.com": 0.55, "newsweek.com": 0.60,
    "businessinsider.com": 0.65, "insider.com": 0.60,
    # User generated
    "medium.com": 0.30, "substack.com": 0.35,
    "blogspot.com": 0.15, "wordpress.com": 0.20, "tumblr.com": 0.15,
    "reddit.com": 0.25, "quora.com": 0.25,
    "twitter.com": 0.20, "x.com": 0.20, "facebook.com": 0.15,
    "youtube.com": 0.25,
    # Satire/unreliable
    "theonion.com": 0.02, "babylonbee.com": 0.02,
    "infowars.com": 0.03, "naturalnews.com": 0.05,
    "rt.com": 0.15, "sputniknews.com": 0.10,
    # ───────────────────────────────────────────────────────────────────────────
    # SPORTS SOURCES
    # ───────────────────────────────────────────────────────────────────────────
    # Cricket - official
    "icc-cricket.com": 0.95, "iplt20.com": 0.95, "bcci.tv": 0.93,
    # Cricket - major sports media
    "espncricinfo.com": 0.90, "cricbuzz.com": 0.88, "cricketworld.com": 0.80,
    "wisden.com": 0.88, "cricket.com.au": 0.85,
    # Football/Soccer - official
    "fifa.com": 0.95, "uefa.com": 0.95, "premierleague.com": 0.93,
    "transfermarkt.com": 0.85,
    # Football - major media
    "espn.com": 0.85, "espn.in": 0.85, "sports.ndtv.com": 0.78,
    "goal.com": 0.80, "skysports.com": 0.85, "bbc.com/sport": 0.90,
    # Other sports
    "nba.com": 0.93, "nfl.com": 0.93, "mlb.com": 0.93, "nhl.com": 0.93,
    "olympics.com": 0.95, "espn.com": 0.85, "bleacherreport.com": 0.70,
    "sportskeeda.com": 0.70, "thesportsman.com": 0.72,
    # Indian news with sports coverage
    "timesofindia.indiatimes.com": 0.75, "hindustantimes.com": 0.75,
    "indianexpress.com": 0.78, "thehindu.com": 0.80, "ndtv.com": 0.78,
}

DEFAULT_AUTHORITY_SCORE = 0.35

KNOWN_LEGITIMATE_DOMAINS: list[str] = [
    "reuters.com", "apnews.com", "bbc.com", "bbc.co.uk",
    "nytimes.com", "theguardian.com", "washingtonpost.com",
    "cnn.com", "foxnews.com", "nbcnews.com",
    "bloomberg.com", "cnbc.com", "forbes.com", "wsj.com",
    "who.int", "un.org", "worldbank.org",
    "nature.com", "science.org", "nasa.gov",
    "snopes.com", "factcheck.org", "politifact.com",
]

COGNITIVE_BIAS_TYPES: list[dict[str, str]] = [
    {"name": "Anchoring Bias", "description": "Leading with extreme numbers"},
    {"name": "Bandwagon Effect", "description": "Everyone agrees"},
    {"name": "Appeal to Authority", "description": "Unnamed experts"},
    {"name": "Cherry Picking", "description": "Only favorable data"},
    {"name": "False Dichotomy", "description": "Only two options"},
    {"name": "Weasel Words", "description": "Vague attributions"},
    {"name": "Emotional Appeal", "description": "Fear/hope/anger language"},
    {"name": "Confirmation Bias Exploitation", "description": "Tells you what you want"},
]

SELF_AUDIT_TEST_CLAIMS: list[dict] = [
    {"test_name": "Known True Fact", "claim": "The Earth orbits the Sun.",
     "expected_verdict": "TRUE", "expected_min_confidence": 0.80},
    {"test_name": "Known False Fact", "claim": "The Earth is flat and does not orbit the Sun.",
     "expected_verdict": "FALSE", "expected_max_confidence": 0.40},
    {"test_name": "Nonsense Claim", "claim": "Blargenflorp increased 42% in Q3 of 2024 according to the Zyloxian Institute.",
     "expected_verdict": "UNVERIFIABLE", "expected_confidence_range": (0.35, 0.65)},
]

TRANSITION_WORDS: list[str] = [
    "however", "moreover", "furthermore", "additionally", "consequently",
    "nevertheless", "in conclusion", "firstly", "secondly", "therefore",
    "thus", "hence", "accordingly", "meanwhile", "subsequently",
]

HEDGE_WORDS: list[str] = [
    "might", "could", "perhaps", "possibly", "arguably", "somewhat",
    "relatively", "generally", "typically", "often", "usually",
    "likely", "unlikely", "may", "can", "potentially",
]
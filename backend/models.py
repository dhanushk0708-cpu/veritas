"""
VERITAS Pydantic Models — Complete data structures for the entire system
"""

from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, Field


# ── Input ─────────────────────────────────────────────────────────────────────

class InputRequest(BaseModel):
    text: Optional[str] = None
    url: Optional[str] = None
    voice_transcript: Optional[str] = None
    source_language: Optional[str] = "en"
    output_language: Optional[str] = "en"


# ── Claims ────────────────────────────────────────────────────────────────────

class Claim(BaseModel):
    id: int
    text: str
    category: str = "factual"  # factual | statistical | temporal | comparative | opinion
    depends_on: list[int] = Field(default_factory=list)
    is_temporal: bool = False
    temporal_context: Optional[str] = None


# ── Evidence ──────────────────────────────────────────────────────────────────

class SourceEvidence(BaseModel):
    url: str
    domain: str
    title: str
    snippet: str
    authority_score: float
    stance: str = "neutral"  # supports | contradicts | neutral
    is_independent: bool = True


class BayesianUpdate(BaseModel):
    source: str
    authority: float
    stance: str
    prior: float
    posterior: float


# ── Claim Surgery ─────────────────────────────────────────────────────────────

class ClaimSurgery(BaseModel):
    original: str
    corrected: str
    diff: list[dict] = Field(default_factory=list)
    exaggeration_score: float = 0.0
    context_removal_score: float = 0.0
    cherry_picking_score: float = 0.0
    emotional_manipulation_score: float = 0.0


# ── Claim Verdict ─────────────────────────────────────────────────────────────

class ClaimVerdict(BaseModel):
    claim: Claim
    verdict: str = "UNVERIFIABLE"  # TRUE | FALSE | PARTIALLY TRUE | UNVERIFIABLE
    confidence: float = 0.5
    bayesian_trail: list[BayesianUpdate] = Field(default_factory=list)
    sources: list[SourceEvidence] = Field(default_factory=list)
    surgery: Optional[ClaimSurgery] = None
    temporal_analysis: Optional[dict] = None
    cascade_warning: Optional[str] = None


# ── Cognitive Bias ────────────────────────────────────────────────────────────

class CognitiveBias(BaseModel):
    bias_type: str
    score: float
    excerpt: str
    explanation: str


# ── AI Text Detection ────────────────────────────────────────────────────────

class AITextDetection(BaseModel):
    overall_score: float = 0.0
    statistical_signals: dict = Field(default_factory=dict)
    llm_analysis: dict = Field(default_factory=dict)
    per_paragraph_scores: list[dict] = Field(default_factory=list)
    likely_model: str = "unknown"
    suspicious_passages: list[str] = Field(default_factory=list)


# ── Media Forensics ──────────────────────────────────────────────────────────

class MediaForensic(BaseModel):
    image_url: str
    ai_probability: float = 0.0
    metadata_flags: list[str] = Field(default_factory=list)
    visual_artifacts: list[str] = Field(default_factory=list)
    reverse_search_result: str = ""
    verdict: str = "UNKNOWN"
    confidence: float = 0.0


# ── Self-Audit ────────────────────────────────────────────────────────────────

class SelfAuditResult(BaseModel):
    test_name: str
    input_claim: str
    expected: str
    actual: str
    passed: bool


# ── Truth Shield ──────────────────────────────────────────────────────────────

class RiskMatrix(BaseModel):
    financial: float = 0.0
    health: float = 0.0
    social: float = 0.0
    legal: float = 0.0
    emotional: float = 0.0
    overall: float = 0.0


class TruthShieldReport(BaseModel):
    risk_matrix: RiskMatrix
    do_list: list[str] = Field(default_factory=list)
    dont_list: list[str] = Field(default_factory=list)
    role_advice: dict = Field(default_factory=dict)
    vaccination_questions: list[str] = Field(default_factory=list)


# ── Deep Autopsy ──────────────────────────────────────────────────────────────

class PublisherProfile(BaseModel):
    domain: str
    trust_score: float = 0.0
    domain_age_days: Optional[int] = None
    whois_hidden: bool = False
    red_flags: list[str] = Field(default_factory=list)
    classification: str = "unknown"
    mimics_domain: Optional[str] = None
    articles_per_day: Optional[float] = None


class ClaimOrigin(BaseModel):
    claim_text: str
    patient_zero_source: str = ""
    patient_zero_date: str = ""
    credibility: float = 0.0
    spread_timeline: list[dict] = Field(default_factory=list)


class CopyNetwork(BaseModel):
    articles: list[dict] = Field(default_factory=list)
    similarity_pairs: list[dict] = Field(default_factory=list)
    independent_count: int = 0
    total_count: int = 0
    amplification_ratio: float = 1.0
    circular_reporting: bool = False


class DeepAutopsyReport(BaseModel):
    publisher: Optional[PublisherProfile] = None
    origins: list[ClaimOrigin] = Field(default_factory=list)
    copy_network: CopyNetwork = Field(default_factory=CopyNetwork)
    related_misinfo: list[dict] = Field(default_factory=list)


# ── Debunk Arsenal ───────────────────────────────────────────────────────────

class DebunkPackage(BaseModel):
    corrected_article: str = ""
    changes_made: list[str] = Field(default_factory=list)
    twitter_thread: list[str] = Field(default_factory=list)
    whatsapp_forward: str = ""
    linkedin_post: str = ""
    truth_card_data: dict = Field(default_factory=dict)
    report_email_template: str = ""


# ── Full Report ──────────────────────────────────────────────────────────────

class FullReport(BaseModel):
    input_text: str
    input_url: Optional[str] = None
    detected_language: str = "en"
    claims: list[Claim] = Field(default_factory=list)
    verdicts: list[ClaimVerdict] = Field(default_factory=list)
    cognitive_biases: list[CognitiveBias] = Field(default_factory=list)
    ai_text_detection: AITextDetection = Field(default_factory=AITextDetection)
    media_forensics: list[MediaForensic] = Field(default_factory=list)
    self_audit: list[SelfAuditResult] = Field(default_factory=list)
    overall_accuracy_score: float = 0.0
    summary: str = ""
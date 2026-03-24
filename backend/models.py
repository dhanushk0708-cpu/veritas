"""
VERITAS Pydantic Models — Complete data structures for the entire system
"""

from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field


# ── Input ─────────────────────────────────────────────────────────────────────

class MediaAttachment(BaseModel):
    id: str
    kind: Literal["image", "screenshot", "audio", "video", "document"] = "image"
    name: str
    mime_type: str
    data: str
    size: Optional[int] = None


class InputRequest(BaseModel):
    text: Optional[str] = None
    url: Optional[str] = None
    video_url: Optional[str] = None
    video_platform: Optional[Literal["youtube"]] = None
    voice_transcript: Optional[str] = None
    source_language: Optional[str] = "en"
    output_language: Optional[str] = "en"
    fast_mode: Optional[bool] = None
    verification_mode: Literal["fast", "balanced", "deep"] = "deep"
    attachments: list[MediaAttachment] = Field(default_factory=list)


# ── Claims ────────────────────────────────────────────────────────────────────

class Claim(BaseModel):
    id: int
    text: str
    category: str = "factual"  # factual | statistical | temporal | comparative | opinion
    depends_on: list[int] = Field(default_factory=list)
    is_temporal: bool = False
    temporal_context: Optional[str] = None
    claim_origin: Optional[str] = None
    source_hint: Optional[str] = None


# ── Evidence ──────────────────────────────────────────────────────────────────

class SourceEvidence(BaseModel):
    url: str
    domain: str
    title: str
    snippet: str
    authority_score: float
    stance: str = "neutral"  # supports | contradicts | neutral
    is_independent: bool = True
    strength: str = "moderate"
    source_type: str = "secondary"
    source_family: str = ""
    recency_score: float = 0.5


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
    evidence_quality: dict = Field(default_factory=dict)
    reasoning: str = ""
    needs_more_evidence: bool = False
    supporting_sources_count: int = 0
    contradicting_sources_count: int = 0
    official_source_used: bool = False
    evidence_tier: str = "weak"
    provider_path: str = ""
    decision_reason: str = ""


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
    name: str = ""
    kind: str = "image"
    mime_type: Optional[str] = None
    ai_probability: float = 0.0
    ocr_confidence: float = 0.0
    media_type: Optional[str] = None
    vision_used: bool = False
    text_recovery_mode: Optional[str] = None
    extraction_notes: list[str] = Field(default_factory=list)
    metadata_flags: list[str] = Field(default_factory=list)
    visual_artifacts: list[str] = Field(default_factory=list)
    reverse_search_result: str = ""
    verdict: str = "UNKNOWN"
    confidence: float = 0.0
    notes: str = ""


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
    video_url: Optional[str] = None
    detected_language: str = "en"
    claims: list[Claim] = Field(default_factory=list)
    verdicts: list[ClaimVerdict] = Field(default_factory=list)
    cognitive_biases: list[CognitiveBias] = Field(default_factory=list)
    ai_text_detection: AITextDetection = Field(default_factory=AITextDetection)
    media_forensics: list[MediaForensic] = Field(default_factory=list)
    self_audit: list[SelfAuditResult] = Field(default_factory=list)
    overall_accuracy_score: float = 0.0
    summary: str = ""
    statistics: dict = Field(default_factory=dict)
    scaling: dict = Field(default_factory=dict)
    verification_mode: Literal["fast", "balanced", "deep"] = "deep"
    fast_mode: bool = False
    fast_mode_stats: dict = Field(default_factory=dict)
    provider_status: dict = Field(default_factory=dict)
    report_generation_mode: str = "structured"
    truth_battles: list[dict] = Field(default_factory=list)
    progressive_report: dict = Field(default_factory=dict)
    evidence_wall: dict = Field(default_factory=dict)
    video_intel: list[dict] = Field(default_factory=list)
    verification_timeline: list[dict] = Field(default_factory=list)
    transparency_steps: list[str] = Field(default_factory=list)

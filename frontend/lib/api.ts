import { useEffect, useRef, useState } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const WS_BASE = API_BASE.replace("http", "ws");

export const SUPPORTED_LANGUAGES = [
  { name: "English", code: "en", speechCode: "en-US" },
  { name: "Hindi", code: "hi", speechCode: "hi-IN" },
  { name: "Spanish", code: "es", speechCode: "es-ES" },
  { name: "French", code: "fr", speechCode: "fr-FR" },
  { name: "German", code: "de", speechCode: "de-DE" },
  { name: "Portuguese", code: "pt", speechCode: "pt-BR" },
  { name: "Japanese", code: "ja", speechCode: "ja-JP" },
  { name: "Korean", code: "ko", speechCode: "ko-KR" },
];

export type AttachmentKind = "image" | "screenshot" | "audio" | "video" | "document";
export type VerificationMode = "fast" | "balanced" | "deep";

export interface MediaAttachment {
  id: string;
  kind: AttachmentKind;
  name: string;
  mime_type: string;
  data: string;
  size?: number;
}

export interface InputRequest {
  text?: string;
  url?: string;
  video_url?: string;
  video_platform?: "youtube";
  voice_transcript?: string;
  source_language?: string;
  output_language?: string;
  fast_mode?: boolean;
  verification_mode?: VerificationMode;
  attachments?: MediaAttachment[];
}

export interface Claim {
  id: number;
  text: string;
  category: string;
  depends_on: number[];
  is_temporal: boolean;
  temporal_context: string | null;
  claim_origin?: string | null;
  source_hint?: string | null;
}

export interface SourceEvidence {
  url: string;
  domain: string;
  title: string;
  snippet: string;
  authority_score: number;
  stance: string;
  strength?: string;
  is_independent?: boolean;
  source_type?: string;
  source_family?: string;
  recency_score?: number;
}

export interface BayesianUpdate {
  source: string;
  authority: number;
  prior: number;
  posterior: number;
  stance: string;
}

export interface CognitiveBias {
  bias_type: string;
  score: number;
  excerpt: string;
  explanation: string;
}

export interface ClaimVerdict {
  claim: Claim;
  verdict: string;
  confidence: number;
  sources: SourceEvidence[];
  bayesian_trail: BayesianUpdate[];
  surgery: {
    corrected?: string;
    diff?: Array<{ type: "unchanged" | "added" | "removed"; text: string }>;
    exaggeration_score?: number;
    context_removal_score?: number;
    cherry_picking_score?: number;
    emotional_manipulation_score?: number;
  } | null;
  temporal_analysis: Record<string, unknown> | null;
  cascade_warning: string | null;
  evidence_quality?: { quality_grade?: string; overall_quality?: number };
  reasoning?: string;
  needs_more_evidence?: boolean;
  supporting_sources_count?: number;
  contradicting_sources_count?: number;
  official_source_used?: boolean;
  evidence_tier?: string;
  provider_path?: string;
  decision_reason?: string;
}

export interface ProviderStatus {
  llm_provider: string;
  llm_available: boolean;
  groq_configured: boolean;
  gemini_configured: boolean;
  tavily_configured: boolean;
  search_provider: string;
  deterministic_fallback: boolean;
}

export interface StreamMessage {
  type: "stream" | "complete" | "error";
  category?: string;
  message?: string;
  timestamp?: number;
  report?: FullReport;
}

export interface RadarItem {
  id: string;
  claim: string;
  source_url: string;
  source: string;
  sector: string;
  risk_score: number;
  signals: string[];
  timestamp: number;
}

export interface TruthBattle {
  claim_id: number;
  claim_text: string;
  winner: string;
  final_confidence: number;
  verdict: string;
  rounds: Array<{
    round: number;
    prosecutor: { name: string; title: string; accent: string; argument: string };
    defender: { name: string; title: string; accent: string; argument: string };
    confidence_after_round: number;
  }>;
}

export interface EvidenceWallGraph {
  nodes: Array<{ id: string; type: string; label: string; verdict?: string; stance?: string; url?: string }>;
  edges: Array<{ id: string; source: string; target: string; label: string }>;
}

export interface FullReport {
  input_text: string;
  input_url?: string;
  video_url?: string;
  detected_language: string;
  claims: Claim[];
  verdicts: ClaimVerdict[];
  cognitive_biases: CognitiveBias[];
  ai_text_detection: { overall_score: number; verdict?: string; likely_model?: string; suspicious_passages?: string[] };
  media_forensics: Array<{
    name: string;
    kind: string;
    mime_type?: string;
    verdict: string;
    ai_probability: number;
    notes: string;
    ocr_confidence?: number;
    media_type?: string;
    vision_used?: boolean;
    text_recovery_mode?: string;
    extraction_notes?: string[];
  }>;
  self_audit: Array<{ test_name: string; expected: string; actual: string; passed: boolean }>;
  overall_accuracy_score: number;
  summary: string;
  statistics: {
    total_claims: number;
    true_count: number;
    false_count: number;
    partial_count: number;
    unverifiable_count: number;
    cascade_failures: number;
  };
  scaling: { chunk_count: number; batch_count: number; estimated_tokens: number };
  verification_mode: VerificationMode;
  fast_mode: boolean;
  fast_mode_stats: {
    max_claims: number;
    elapsed_seconds: number;
    within_target: boolean;
    sources_found: number;
  };
  provider_status: ProviderStatus;
  report_generation_mode: "structured" | "structured+llm";
  truth_battles: TruthBattle[];
  progressive_report: {
    quick_verdict: { claims_checked: number; headline: string };
    evidence_phase: { claims_total: number; sources_found: number };
    full_report: { truth_battles: number; debates_completed: number };
  };
  evidence_wall: EvidenceWallGraph;
  video_intel: Array<{
    video_source_url: string;
    video_platform: string;
    video_title: string;
    transcript_available: boolean;
    transcript_language?: string | null;
    video_claim_origin: string;
    extraction_notes: string[];
  }>;
  verification_timeline: StreamMessage[];
  transparency_steps: string[];
}

export interface TruthShieldReport {
  risk_matrix: {
    financial: number;
    health: number;
    social: number;
    legal: number;
    emotional: number;
    overall: number;
  };
  do_list: string[];
  dont_list: string[];
  role_advice: Record<string, string>;
  vaccination_questions: string[];
}

export interface DeepAutopsyReport {
  publisher: any | null;
  origins: any[];
  copy_network: any;
  related_misinfo: any[];
}

export interface DebunkPackage {
  corrected_article: string;
  changes_made: string[];
  twitter_thread: string[];
  whatsapp_forward: string;
  linkedin_post: string;
  truth_card_data: any;
  report_email_template: string;
}

export async function startVerification(input: InputRequest): Promise<{ job_id: string }> {
  const response = await fetch(`${API_BASE}/api/verify`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  if (!response.ok) {
    const errorBody = await response.json().catch(() => ({ detail: "Verification failed" }));
    throw new Error(errorBody.detail || "Verification failed");
  }
  return response.json();
}

export async function getReport(jobId: string) {
  const response = await fetch(`${API_BASE}/api/report/${jobId}`);
  return response.json();
}

export async function fetchRadar(limit = 6): Promise<RadarItem[]> {
  const response = await fetch(`${API_BASE}/api/radar?limit=${limit}`);
  if (!response.ok) {
    throw new Error("Unable to load misinformation radar");
  }
  const data = await response.json();
  return data.items || [];
}

export async function generateShield(jobId: string) {
  const response = await fetch(`${API_BASE}/api/report/${jobId}/shield`, { method: "POST" });
  const data = await response.json();
  return data.shield;
}

export async function generateAutopsy(jobId: string) {
  const response = await fetch(`${API_BASE}/api/report/${jobId}/autopsy`, { method: "POST" });
  const data = await response.json();
  return data.autopsy;
}

export async function generateDebunk(jobId: string) {
  const response = await fetch(`${API_BASE}/api/report/${jobId}/debunk`, { method: "POST" });
  const data = await response.json();
  return data.debunk;
}

export async function generateNarration(jobId: string, language: string) {
  const response = await fetch(`${API_BASE}/api/report/${jobId}/narrate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ language }),
  });
  const data = await response.json();
  return data.narration as string;
}

export async function translateReport(jobId: string, language: string) {
  const response = await fetch(`${API_BASE}/api/report/${jobId}/translate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ language }),
  });
  const data = await response.json();
  return data.translated;
}

export function verdictColor(verdict: string) {
  switch (verdict) {
    case "TRUE":
      return "#36d399";
    case "FALSE":
      return "#fb7185";
    case "PARTIALLY TRUE":
      return "#fbbf24";
    default:
      return "#94a3b8";
  }
}

export function useVerificationStream(jobId: string | null) {
  const [messages, setMessages] = useState<StreamMessage[]>([]);
  const [report, setReport] = useState<FullReport | null>(null);
  const [isComplete, setIsComplete] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const finishedRef = useRef(false);
  const pollRef = useRef<number | null>(null);

  useEffect(() => {
    if (!jobId) {
      setMessages([]);
      setReport(null);
      setIsComplete(false);
      setError(null);
      finishedRef.current = false;
      return;
    }

    setMessages([]);
    setReport(null);
    setIsComplete(false);
    setError(null);
    finishedRef.current = false;

    const socket = new WebSocket(`${WS_BASE}/api/stream-verification/${jobId}`);

    socket.onmessage = (event) => {
      const payload: StreamMessage = JSON.parse(event.data);
      if (payload.type === "stream") {
        setMessages((current) => [...current, payload]);
        return;
      }
      if (payload.type === "complete" && payload.report) {
        finishedRef.current = true;
        setReport(payload.report);
        setIsComplete(true);
        socket.close();
        return;
      }
      if (payload.type === "error") {
        finishedRef.current = true;
        setError(payload.message || "Verification failed");
        setIsComplete(true);
      }
    };

    socket.onerror = () => {
      setError("Streaming connection failed");
    };

    socket.onclose = () => {
      if (finishedRef.current) {
        return;
      }
      pollRef.current = window.setInterval(async () => {
        const data = await getReport(jobId);
        if (data.status === "complete" && data.report) {
          setReport(data.report);
          setIsComplete(true);
          if (pollRef.current) {
            window.clearInterval(pollRef.current);
          }
        }
        if (data.status === "error") {
          setError(data.errors?.join("; ") || "Verification failed");
          setIsComplete(true);
          if (pollRef.current) {
            window.clearInterval(pollRef.current);
          }
        }
      }, 2000);
    };

    return () => {
      finishedRef.current = true;
      if (pollRef.current) {
        window.clearInterval(pollRef.current);
        pollRef.current = null;
      }
      socket.close();
    };
  }, [jobId]);

  return { messages, report, isComplete, error };
}

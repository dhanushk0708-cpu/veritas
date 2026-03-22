// ═══════════════════════════════════════════════════════════════════════════════
// VERITAS API Client + WebSocket Hook + TypeScript Interfaces
// ═══════════════════════════════════════════════════════════════════════════════

import { useState, useEffect, useRef, useCallback } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const WS_BASE = API_BASE.replace("http", "ws");

// ── Supported Languages ───────────────────────────────────────────────────────

export const SUPPORTED_LANGUAGES = [
  { name: "English", code: "en", speechCode: "en-US" },
  { name: "Spanish", code: "es", speechCode: "es-ES" },
  { name: "French", code: "fr", speechCode: "fr-FR" },
  { name: "German", code: "de", speechCode: "de-DE" },
  { name: "Italian", code: "it", speechCode: "it-IT" },
  { name: "Portuguese", code: "pt", speechCode: "pt-BR" },
  { name: "Hindi", code: "hi", speechCode: "hi-IN" },
  { name: "Chinese", code: "zh", speechCode: "zh-CN" },
  { name: "Japanese", code: "ja", speechCode: "ja-JP" },
  { name: "Korean", code: "ko", speechCode: "ko-KR" },
  { name: "Arabic", code: "ar", speechCode: "ar-SA" },
  { name: "Russian", code: "ru", speechCode: "ru-RU" },
];

// ── Type Definitions ─────────────────────────────────────────────────────────

export interface InputRequest {
  text?: string;
  url?: string;
  voice_transcript?: string;
  source_language?: string;
  output_language?: string;
}

export interface Claim {
  id: number;
  text: string;
  category: string;
  depends_on: number[];
  is_temporal: boolean;
  temporal_context: string | null;
}

export interface BayesianUpdate {
  source: string;
  authority: number;
  stance: string;
  strength?: string;
  effective_authority?: number;
  prior: number;
  posterior: number;
}

export interface SourceEvidence {
  url: string;
  domain: string;
  title: string;
  snippet: string;
  authority_score: number;
  stance: string;
  strength?: string;
  is_independent: boolean;
}

export interface DiffSegment {
  type: "unchanged" | "removed" | "added";
  text: string;
}

export interface ClaimSurgery {
  original: string;
  corrected: string;
  what_is_wrong?: string;
  diff: DiffSegment[];
  exaggeration_score: number;
  context_removal_score: number;
  cherry_picking_score: number;
  emotional_manipulation_score: number;
}

export interface ClaimVerdict {
  claim: Claim;
  verdict: string;
  confidence: number;
  bayesian_trail: BayesianUpdate[];
  sources: SourceEvidence[];
  surgery: ClaimSurgery | null;
  temporal_analysis: any | null;
  cascade_warning: string | null;
  consensus?: any;
  evidence_quality?: any;
}

export interface CognitiveBias {
  bias_type: string;
  score: number;
  excerpt: string;
  explanation: string;
}

export interface AITextDetection {
  overall_score: number;
  verdict?: string;
  statistical_signals: any;
  llm_analysis: any;
  per_paragraph_scores: any[];
  likely_model: string;
  suspicious_passages: string[];
  signals_found?: string[];
}

export interface MediaForensic {
  image_url: string;
  ai_probability: number;
  metadata_flags: string[];
  visual_artifacts: string[];
  reverse_search_result: string;
  verdict: string;
  confidence: number;
}

export interface SelfAuditResult {
  test_name: string;
  input_claim: string;
  expected: string;
  actual: string;
  passed: boolean;
}

export interface FullReport {
  input_text: string;
  input_url?: string;
  detected_language: string;
  claims: Claim[];
  verdicts: ClaimVerdict[];
  cognitive_biases: CognitiveBias[];
  ai_text_detection: AITextDetection;
  media_forensics: MediaForensic[];
  self_audit: SelfAuditResult[];
  overall_accuracy_score: number;
  summary: string;
  statistics?: any;
}

export interface StreamMessage {
  type: "stream" | "complete" | "error";
  category?: string;
  message?: string;
  timestamp?: number;
  report?: FullReport;
}

export interface RiskMatrix {
  financial: number;
  health: number;
  social: number;
  legal: number;
  emotional: number;
  overall: number;
}

export interface TruthShieldReport {
  risk_matrix: RiskMatrix;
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

// ── API Functions ────────────────────────────────────────────────────────────

export async function startVerification(input: InputRequest): Promise<{ job_id: string }> {
  const res = await fetch(`${API_BASE}/api/verify`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Request failed" }));
    throw new Error(err.detail || "Verification failed");
  }
  return res.json();
}

export async function getReport(jobId: string): Promise<any> {
  const res = await fetch(`${API_BASE}/api/report/${jobId}`);
  return res.json();
}

export async function generateShield(jobId: string): Promise<TruthShieldReport> {
  const res = await fetch(`${API_BASE}/api/report/${jobId}/shield`, { method: "POST" });
  if (!res.ok) throw new Error("Shield generation failed");
  const data = await res.json();
  return data.shield;
}

export async function generateAutopsy(jobId: string): Promise<DeepAutopsyReport> {
  const res = await fetch(`${API_BASE}/api/report/${jobId}/autopsy`, { method: "POST" });
  if (!res.ok) throw new Error("Autopsy generation failed");
  const data = await res.json();
  return data.autopsy;
}

export async function generateDebunk(jobId: string): Promise<DebunkPackage> {
  const res = await fetch(`${API_BASE}/api/report/${jobId}/debunk`, { method: "POST" });
  if (!res.ok) throw new Error("Debunk generation failed");
  const data = await res.json();
  return data.debunk;
}

export async function generateNarration(jobId: string, language: string): Promise<string> {
  const res = await fetch(`${API_BASE}/api/report/${jobId}/narrate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ language }),
  });
  if (!res.ok) throw new Error("Narration failed");
  const data = await res.json();
  return data.narration;
}

export async function translateReport(jobId: string, language: string): Promise<any> {
  const res = await fetch(`${API_BASE}/api/report/${jobId}/translate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ language }),
  });
  if (!res.ok) throw new Error("Translation failed");
  const data = await res.json();
  return data.translated_report;
}

// ── WebSocket Hook ───────────────────────────────────────────────────────────

export function useVerificationStream(jobId: string | null) {
  const [messages, setMessages] = useState<StreamMessage[]>([]);
  const [report, setReport] = useState<FullReport | null>(null);
  const [isComplete, setIsComplete] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    if (!jobId) return;

    setMessages([]);
    setReport(null);
    setIsComplete(false);
    setError(null);

    const ws = new WebSocket(`${WS_BASE}/api/ws/${jobId}`);
    wsRef.current = ws;

    ws.onmessage = (event) => {
      try {
        const data: StreamMessage = JSON.parse(event.data);
        if (data.type === "complete" && data.report) {
          setReport(data.report);
          setIsComplete(true);
        } else if (data.type === "error") {
          setError(data.message || "Unknown error");
          setIsComplete(true);
        } else if (data.type === "stream") {
          setMessages((prev) => [...prev, data]);
        }
      } catch (e) {
        console.error("WS parse error:", e);
      }
    };

    ws.onerror = () => {
      setError("WebSocket connection error");
    };

    ws.onclose = () => {
      if (!isComplete) {
        // Fallback: poll for report
        const poll = setInterval(async () => {
          try {
            const data = await getReport(jobId);
            if (data.status === "complete" && data.report) {
              setReport(data.report);
              setIsComplete(true);
              clearInterval(poll);
            } else if (data.status === "error") {
              setError(data.errors?.join("; ") || "Pipeline error");
              setIsComplete(true);
              clearInterval(poll);
            }
          } catch {
            clearInterval(poll);
          }
        }, 2000);
        return () => clearInterval(poll);
      }
    };

    return () => {
      ws.close();
    };
  }, [jobId]);

  return { messages, report, isComplete, error };
}

// ── Verdict color helpers ────────────────────────────────────────────────────

export function verdictColor(verdict: string): string {
  switch (verdict) {
    case "TRUE": return "#22c55e";
    case "FALSE": return "#ef4444";
    case "PARTIALLY TRUE": return "#f59e0b";
    default: return "#6b7280";
  }
}

export function verdictBg(verdict: string): string {
  switch (verdict) {
    case "TRUE": return "bg-green-500/10 border-green-500/30";
    case "FALSE": return "bg-red-500/10 border-red-500/30";
    case "PARTIALLY TRUE": return "bg-amber-500/10 border-amber-500/30";
    default: return "bg-gray-500/10 border-gray-500/30";
  }
}

export function verdictEmoji(verdict: string): string {
  switch (verdict) {
    case "TRUE": return "✅";
    case "FALSE": return "❌";
    case "PARTIALLY TRUE": return "⚠️";
    default: return "❓";
  }
}
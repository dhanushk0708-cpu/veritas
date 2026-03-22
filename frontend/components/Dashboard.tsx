"use client";
import React, { useState } from "react";
import {
  ChevronDown, ChevronRight, ExternalLink, Shield, AlertTriangle,
  CheckCircle, XCircle, HelpCircle, Clock, Layers, Brain,
} from "lucide-react";
import type { FullReport, ClaimVerdict, CognitiveBias } from "@/lib/api";
import { verdictColor, verdictBg, verdictEmoji } from "@/lib/api";
import {
  BayesianGauge, DependencyGraph, ManipulationRadar,
  TruthTimeline, AIHeatmap, ScoreGauge,
} from "./Visualizations";

interface DashboardProps {
  report: FullReport;
}

export default function Dashboard({ report }: DashboardProps) {
  const { verdicts, claims, cognitive_biases, ai_text_detection, media_forensics, self_audit } = report;
  const stats = report.statistics || {};

  return (
    <div className="space-y-6 animate-fade-in">
      {/* ── Overall Score Banner ─────────────────────────────────────── */}
      <div className="bg-gray-900 border border-gray-800 rounded-xl p-6">
        <div className="flex flex-col md:flex-row items-center gap-6">
          <ScoreGauge score={report.overall_accuracy_score} size={140} label="Accuracy" />
          <div className="flex-1 space-y-3">
            <h2 className="text-xl font-bold">Verification Report</h2>
            <p className="text-gray-300 text-sm">{report.summary}</p>
            <div className="flex flex-wrap gap-3 text-sm">
              <Badge color="green">{stats.true_count || 0} True</Badge>
              <Badge color="red">{stats.false_count || 0} False</Badge>
              <Badge color="amber">{stats.partial_count || 0} Partial</Badge>
              <Badge color="gray">{stats.unverifiable_count || 0} Unverifiable</Badge>
              {stats.cascade_failures > 0 && (
                <Badge color="rose">⚠ {stats.cascade_failures} Cascade</Badge>
              )}
            </div>
            <div className="flex flex-wrap gap-2 text-xs text-gray-400">
              <span>Language: {report.detected_language}</span>
              {ai_text_detection?.overall_score > 50 && (
                <span className="text-orange-400">
                  ⚠ AI-generated: {ai_text_detection.overall_score}%
                </span>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* ── Original Text with Highlighted Claims ────────────────────── */}
      <div className="bg-gray-900 border border-gray-800 rounded-xl p-6">
        <h3 className="text-lg font-semibold mb-4 flex items-center gap-2">
          <Layers className="w-5 h-5 text-blue-400" /> Original Text
        </h3>
        <HighlightedText text={report.input_text} verdicts={verdicts} />
        <div className="flex gap-4 mt-3 text-xs text-gray-500">
          <span className="flex items-center gap-1"><span className="w-3 h-1 bg-green-500 rounded" /> True</span>
          <span className="flex items-center gap-1"><span className="w-3 h-1 bg-red-500 rounded" /> False</span>
          <span className="flex items-center gap-1"><span className="w-3 h-1 bg-amber-500 rounded" /> Partial</span>
          <span className="flex items-center gap-1"><span className="w-3 h-1 bg-gray-500 rounded" /> Unverifiable</span>
        </div>
      </div>

      {/* ── Dependency Graph ─────────────────────────────────────────── */}
      {claims.length > 1 && (
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-6">
          <h3 className="text-lg font-semibold mb-4">Claim Dependency Graph</h3>
          <DependencyGraph claims={claims} verdicts={verdicts} />
        </div>
      )}

      {/* ── Claim Cards ──────────────────────────────────────────────── */}
      <div className="space-y-3">
        <h3 className="text-lg font-semibold">Claim Verdicts</h3>
        {verdicts.map((v, i) => (
          <ClaimCard key={i} verdict={v} />
        ))}
      </div>

      {/* ── Visualizations Row ───────────────────────────────────────── */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Cognitive Bias Radar */}
        {cognitive_biases && cognitive_biases.length > 0 && (
          <div className="bg-gray-900 border border-gray-800 rounded-xl p-6">
            <h3 className="text-sm font-semibold mb-3 flex items-center gap-2">
              <Brain className="w-4 h-4 text-purple-400" /> Manipulation Radar
            </h3>
            <ManipulationRadar biases={cognitive_biases} />
            <div className="mt-3 space-y-2">
              {cognitive_biases.map((b, i) => (
                <div key={i} className="text-xs border border-gray-700 rounded p-2">
                  <div className="flex justify-between">
                    <span className="font-medium text-purple-300">{b.bias_type}</span>
                    <span className="text-gray-400">{b.score}/10</span>
                  </div>
                  <p className="text-gray-400 mt-1 italic">&ldquo;{b.excerpt.substring(0, 80)}...&rdquo;</p>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* AI Text Detection */}
        {ai_text_detection && (
          <div className="bg-gray-900 border border-gray-800 rounded-xl p-6">
            <h3 className="text-sm font-semibold mb-3">AI Text Detection</h3>
            <div className="flex items-center gap-4 mb-4">
              <ScoreGauge
                score={ai_text_detection.overall_score || 0}
                size={90}
                label="AI Prob"
              />
              <div className="text-sm space-y-1">
                <p className="text-gray-300">{ai_text_detection.verdict || "Unknown"}</p>
                <p className="text-xs text-gray-400">
                  Model guess: {ai_text_detection.likely_model || "unknown"}
                </p>
              </div>
            </div>
            <AIHeatmap paragraphScores={ai_text_detection.per_paragraph_scores || []} />
          </div>
        )}
      </div>

      {/* ── Media Forensics ──────────────────────────────────────────── */}
      {media_forensics && media_forensics.length > 0 && (
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-6">
          <h3 className="text-sm font-semibold mb-4">Media Forensics</h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {media_forensics.map((mf, i) => (
              <div
                key={i}
                className={`border rounded-lg overflow-hidden ${
                  mf.ai_probability > 50 ? "border-red-500/50" : "border-green-500/50"
                }`}
              >
                <div className="h-32 bg-gray-800 flex items-center justify-center overflow-hidden">
                  <img
                    src={mf.image_url}
                    alt={`Image ${i + 1}`}
                    className="max-h-full max-w-full object-contain"
                    onError={(e) => {
                      (e.target as HTMLImageElement).src = "";
                      (e.target as HTMLImageElement).alt = "Failed to load";
                    }}
                  />
                </div>
                <div className="p-3 space-y-1">
                  <div className="flex justify-between text-xs">
                    <span className="text-gray-400">{mf.verdict}</span>
                    <span className={mf.ai_probability > 50 ? "text-red-400" : "text-green-400"}>
                      {mf.ai_probability}% AI
                    </span>
                  </div>
                  {mf.metadata_flags.length > 0 && (
                    <p className="text-[10px] text-gray-500">{mf.metadata_flags.join(", ")}</p>
                  )}
                  <p className="text-[10px] text-gray-500">{mf.reverse_search_result}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* ── Self-Audit ───────────────────────────────────────────────── */}
      {self_audit && self_audit.length > 0 && (
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-6">
          <h3 className="text-sm font-semibold mb-3">Self-Audit (Hallucination Honeypot)</h3>
          <div className="space-y-2">
            {self_audit.map((a, i) => (
              <div
                key={i}
                className={`flex items-center gap-3 text-xs px-3 py-2 rounded border ${
                  a.passed ? "border-green-500/30 bg-green-500/5" : "border-red-500/30 bg-red-500/5"
                }`}
              >
                {a.passed ? (
                  <CheckCircle className="w-4 h-4 text-green-400 shrink-0" />
                ) : (
                  <XCircle className="w-4 h-4 text-red-400 shrink-0" />
                )}
                <span className="font-medium">{a.test_name}</span>
                <span className="text-gray-500 ml-auto">
                  Expected: {a.expected} | Got: {a.actual}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// Sub-components
// ═══════════════════════════════════════════════════════════════════════════════

function Badge({ color, children }: { color: string; children: React.ReactNode }) {
  const colorMap: Record<string, string> = {
    green: "bg-green-500/10 text-green-400 border-green-500/30",
    red: "bg-red-500/10 text-red-400 border-red-500/30",
    amber: "bg-amber-500/10 text-amber-400 border-amber-500/30",
    gray: "bg-gray-500/10 text-gray-400 border-gray-500/30",
    rose: "bg-rose-500/10 text-rose-400 border-rose-500/30",
  };
  return (
    <span className={`px-2 py-0.5 rounded-full border text-xs font-medium ${colorMap[color] || colorMap.gray}`}>
      {children}
    </span>
  );
}

function HighlightedText({ text, verdicts }: { text: string; verdicts: ClaimVerdict[] }) {
  if (!text || !verdicts.length) return <p className="text-gray-300 text-sm whitespace-pre-wrap">{text}</p>;

  let highlighted = text;
  const sortedVerdicts = [...verdicts].sort(
    (a, b) => b.claim.text.length - a.claim.text.length
  );

  const segments: { text: string; verdict?: string }[] = [];
  let remaining = text;

  // Simple approach: find and mark claim texts
  for (const v of sortedVerdicts) {
    const idx = remaining.indexOf(v.claim.text.substring(0, 50));
    if (idx >= 0) {
      // Found a rough match
    }
  }

  // Fallback: just show the text with a note
  return (
    <div className="text-sm text-gray-300 whitespace-pre-wrap leading-relaxed max-h-60 overflow-y-auto">
      {text.substring(0, 2000)}
      {text.length > 2000 && <span className="text-gray-500">... [truncated]</span>}
    </div>
  );
}

function ClaimCard({ verdict }: { verdict: ClaimVerdict }) {
  const [expanded, setExpanded] = useState(false);
  const [activeTab, setActiveTab] = useState<"evidence" | "bayes" | "surgery" | "timeline">("evidence");

  const { claim, confidence, bayesian_trail, sources, surgery, temporal_analysis, cascade_warning } = verdict;
  const color = verdictColor(verdict.verdict);

  return (
    <div
      className={`border rounded-xl overflow-hidden animate-slide-up ${verdictBg(verdict.verdict)}`}
      style={{ borderColor: `${color}40` }}
    >
      {/* Header */}
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full flex items-center gap-3 px-4 py-3 text-left hover:bg-white/5 transition"
      >
        <span className="text-lg">{verdictEmoji(verdict.verdict)}</span>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <span className="text-xs font-bold uppercase tracking-wide" style={{ color }}>
              {verdict.verdict}
            </span>
            <span className="text-xs text-gray-500">#{claim.id} · {claim.category}</span>
            {claim.is_temporal && <Clock className="w-3 h-3 text-amber-400" />}
          </div>
          <p className="text-sm text-gray-200 mt-0.5 truncate">{claim.text}</p>
        </div>
        {/* Confidence bar */}
        <div className="w-20 shrink-0">
          <div className="text-xs text-right mb-0.5" style={{ color }}>
            {Math.round(confidence * 100)}%
          </div>
          <div className="h-1.5 bg-gray-700 rounded-full overflow-hidden">
            <div
              className="h-full rounded-full"
              style={{ width: `${confidence * 100}%`, background: color }}
            />
          </div>
        </div>
        {expanded ? <ChevronDown className="w-4 h-4 text-gray-400" /> : <ChevronRight className="w-4 h-4 text-gray-400" />}
      </button>

      {/* Cascade warning */}
      {cascade_warning && (
        <div className="mx-4 mb-2 px-3 py-2 bg-red-500/10 border border-red-500/30 rounded text-xs text-red-300 flex items-start gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
          <span>{cascade_warning}</span>
        </div>
      )}

      {/* Expanded content */}
      {expanded && (
        <div className="border-t border-gray-800">
          {/* Tabs */}
          <div className="flex border-b border-gray-800">
            {(["evidence", "bayes", ...(surgery ? ["surgery"] as const : []), ...(temporal_analysis ? ["timeline"] as const : [])] as const).map(
              (tab) => (
                <button
                  key={tab}
                  onClick={() => setActiveTab(tab)}
                  className={`px-4 py-2 text-xs font-medium capitalize transition ${
                    activeTab === tab
                      ? "text-blue-400 border-b-2 border-blue-400"
                      : "text-gray-500 hover:text-gray-300"
                  }`}
                >
                  {tab}
                </button>
              )
            )}
          </div>

          <div className="p-4">
            {activeTab === "evidence" && (
              <div className="space-y-2">
                {sources.length === 0 && <p className="text-gray-500 text-xs">No sources found</p>}
                {sources.map((s, i) => (
                  <div key={i} className="flex items-start gap-3 text-xs border border-gray-800 rounded p-2">
                    <div
                      className={`px-1.5 py-0.5 rounded text-[10px] font-bold uppercase ${
                        s.stance === "supports"
                          ? "bg-green-500/20 text-green-400"
                          : s.stance === "contradicts"
                          ? "bg-red-500/20 text-red-400"
                          : "bg-gray-500/20 text-gray-400"
                      }`}
                    >
                      {s.stance}
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-medium text-gray-200">{s.domain}</span>
                        <span className="text-gray-500">authority: {s.authority_score}</span>
                        <a
                          href={s.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-blue-400 hover:text-blue-300"
                        >
                          <ExternalLink className="w-3 h-3" />
                        </a>
                      </div>
                      <p className="text-gray-400 mt-0.5">{s.snippet.substring(0, 200)}</p>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {activeTab === "bayes" && (
              <BayesianGauge trail={bayesian_trail} />
            )}

            {activeTab === "surgery" && surgery && (
              <div className="space-y-3">
                {surgery.what_is_wrong && (
                  <p className="text-xs text-red-300 bg-red-500/10 px-3 py-2 rounded">
                    <strong>Error:</strong> {surgery.what_is_wrong}
                  </p>
                )}
                <div className="bg-gray-800/50 rounded p-3 text-sm">
                  {surgery.diff.map((seg, i) => (
                    <span
                      key={i}
                      className={
                        seg.type === "removed" ? "diff-removed" :
                        seg.type === "added" ? "diff-added" : "diff-unchanged"
                      }
                    >
                      {seg.text}{" "}
                    </span>
                  ))}
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <DistortionBar label="Exaggeration" score={surgery.exaggeration_score} />
                  <DistortionBar label="Context Removal" score={surgery.context_removal_score} />
                  <DistortionBar label="Cherry Picking" score={surgery.cherry_picking_score} />
                  <DistortionBar label="Emotional" score={surgery.emotional_manipulation_score} />
                </div>
              </div>
            )}

            {activeTab === "timeline" && temporal_analysis && (
              <div className="space-y-3">
                <div className="text-xs text-gray-400 space-y-1">
                  <p>Half-life: {temporal_analysis.truth_half_life}</p>
                  <p>Freshness: {Math.round((temporal_analysis.freshness_score || 0.5) * 100)}%</p>
                  {temporal_analysis.freshness_warning && (
                    <p className="text-amber-400">⚠ {temporal_analysis.freshness_warning}</p>
                  )}
                </div>
                <TruthTimeline timeline={temporal_analysis.truth_timeline || []} />
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function DistortionBar({ label, score }: { label: string; score: number }) {
  const color = score >= 7 ? "bg-red-500" : score >= 4 ? "bg-amber-500" : "bg-green-500";
  return (
    <div className="text-xs">
      <div className="flex justify-between text-gray-400 mb-0.5">
        <span>{label}</span>
        <span>{score}/10</span>
      </div>
      <div className="h-1.5 bg-gray-700 rounded-full overflow-hidden">
        <div className={`h-full rounded-full ${color}`} style={{ width: `${score * 10}%` }} />
      </div>
    </div>
  );
}
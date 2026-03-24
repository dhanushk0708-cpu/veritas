"use client";

import { useState } from "react";
import { Brain, FileSearch, Globe2, ShieldAlert } from "lucide-react";
import type { ClaimVerdict, DebunkPackage, FullReport, RadarItem, StreamMessage } from "@/lib/api";
import { generateDebunk, verdictColor } from "@/lib/api";
import { DebunkArsenalModal } from "@/components/ActionModals";
import EvidenceWall from "@/components/EvidenceWall";
import FastModeIndicator from "@/components/FastModeIndicator";
import MisinfoRadar from "@/components/MisinfoRadar";
import StoryPanel from "@/components/StoryPanel";
import TruthBattleArena from "@/components/TruthBattleArena";
import VerificationStream from "@/components/VerificationStream";

interface DashboardProps {
  jobId: string | null;
  report: FullReport | null;
  messages: StreamMessage[];
  radar: RadarItem[];
  radarLoading: boolean;
}

export default function Dashboard({ jobId, report, messages, radar, radarLoading }: DashboardProps) {
  const [debunkOpen, setDebunkOpen] = useState(false);
  const [debunkLoading, setDebunkLoading] = useState(false);
  const [debunkError, setDebunkError] = useState<string | null>(null);
  const [debunkData, setDebunkData] = useState<DebunkPackage | null>(null);

  async function handleOpenDebunk() {
    if (!jobId) {
      return;
    }
    setDebunkOpen(true);
    if (debunkData || debunkLoading) {
      return;
    }
    setDebunkLoading(true);
    setDebunkError(null);
    try {
      const data = await generateDebunk(jobId);
      setDebunkData(data);
    } catch (error) {
      setDebunkError(error instanceof Error ? error.message : "Unable to generate corrected article");
    } finally {
      setDebunkLoading(false);
    }
  }

  return (
    <div className="space-y-5">
      <div className="rounded-[2rem] border border-slate-800 bg-[radial-gradient(circle_at_top,rgba(56,189,248,0.16),transparent_45%),linear-gradient(180deg,rgba(2,6,23,0.98),rgba(15,23,42,0.98))] p-6 shadow-[0_24px_80px_rgba(2,6,23,0.55)]">
        <p className="text-xs uppercase tracking-[0.4em] text-cyan-200/55">Truth Command Center</p>
        <div className="mt-4 grid gap-4 lg:grid-cols-[1.1fr_0.9fr]">
          <div>
            <h1 className="text-3xl font-semibold tracking-tight text-white">VERITAS War Room</h1>
            <p className="mt-3 max-w-2xl text-sm leading-7 text-slate-300">
              Large text, screenshots, and multi-claim narratives are routed through a retrieval-first verification
              pipeline with visible source provenance, contradiction checks, adversarial debate, and an evidence graph.
            </p>
          </div>
          <FastModeIndicator report={report} messages={messages} />
        </div>
      </div>

      <div className="grid gap-5 xl:grid-cols-[0.95fr_1.05fr]">
        <MisinfoRadar items={radar} loading={radarLoading} />
        <VerificationStream messages={messages} report={report} />
      </div>

      {report && (
        <>
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            <StatCard label="Accuracy" value={`${Math.round(report.overall_accuracy_score)}%`} icon={<ShieldAlert className="h-5 w-5" />} tone="emerald" />
            <StatCard label="Claims" value={`${report.statistics.total_claims}`} icon={<FileSearch className="h-5 w-5" />} tone="cyan" />
            <StatCard label="Language" value={report.detected_language.toUpperCase()} icon={<Globe2 className="h-5 w-5" />} tone="amber" />
            <StatCard label="AI Probability" value={`${report.ai_text_detection?.overall_score || 0}%`} icon={<Brain className="h-5 w-5" />} tone="violet" />
          </div>

          <div className="grid gap-5 xl:grid-cols-[1fr_0.95fr]">
            <div className="rounded-3xl border border-slate-800 bg-slate-950/80 p-5">
              <p className="text-xs uppercase tracking-[0.3em] text-slate-500">Claims List</p>
              <h3 className="mt-2 text-lg font-semibold text-white">Priority claims</h3>
              <div className="mt-5 space-y-3">
                {report.verdicts.map((verdict) => (
                  <div key={verdict.claim.id} className="rounded-2xl border border-white/8 bg-white/[0.03] p-4">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <p className="text-xs uppercase tracking-[0.22em] text-slate-500">Claim {verdict.claim.id}</p>
                        <p className="mt-1 text-sm text-white">{verdict.claim.text}</p>
                      </div>
                      <div className="text-right">
                        <p className="text-sm font-semibold" style={{ color: verdictColor(verdict.verdict) }}>
                          {verdict.verdict}
                        </p>
                        <p className="text-xs text-slate-400">{Math.round(verdict.confidence * 100)}% confidence</p>
                      </div>
                    </div>
                    <div className="mt-3 flex flex-wrap gap-2 text-xs text-slate-400">
                      <span>{verdict.sources.length} sources</span>
                      <span>{verdict.supporting_sources_count || 0} support</span>
                      <span>{verdict.contradicting_sources_count || 0} contradict</span>
                      {verdict.evidence_quality?.quality_grade && <span>Evidence {verdict.evidence_quality.quality_grade}</span>}
                      {verdict.official_source_used && <Badge label="Official" tone="emerald" />}
                      {verdict.sources.some((source) => source.is_independent) && <Badge label="Independent" tone="cyan" />}
                      {verdict.sources.some((source) => source.source_type === "fact_checker") && <Badge label="Fact-check" tone="amber" />}
                      {(verdict.needs_more_evidence || verdict.confidence < 0.65) && <Badge label="Low confidence" tone="rose" />}
                      {verdict.cascade_warning && <span className="text-rose-300">Cascade risk</span>}
                    </div>
                    {verdict.decision_reason && <p className="mt-3 text-sm leading-6 text-slate-300">{verdict.decision_reason}</p>}
                    <CorrectionPanel verdict={verdict} />
                  </div>
                ))}
              </div>
            </div>

            <TruthBattleArena battles={report.truth_battles} />
          </div>

          <div className="grid gap-5 xl:grid-cols-[1.05fr_0.95fr]">
            <EvidenceWall graph={report.evidence_wall} />

            <div className="rounded-3xl border border-slate-800 bg-slate-950/80 p-5">
              <p className="text-xs uppercase tracking-[0.3em] text-slate-500">Evidence Summary</p>
              <h3 className="mt-2 text-lg font-semibold text-white">Case brief</h3>
              <p className="mt-4 text-sm leading-7 text-slate-300">{report.summary}</p>

              <div className="mt-5 grid gap-3 sm:grid-cols-2">
                <MiniCard label="True" value={`${report.statistics.true_count}`} tone="emerald" />
                <MiniCard label="False" value={`${report.statistics.false_count}`} tone="rose" />
                <MiniCard label="Partial" value={`${report.statistics.partial_count}`} tone="amber" />
                <MiniCard label="Unknown" value={`${report.statistics.unverifiable_count}`} tone="slate" />
              </div>

              <div className="mt-5 rounded-2xl border border-white/8 bg-black/20 p-4">
                <p className="text-xs uppercase tracking-[0.24em] text-slate-500">Verification Provenance</p>
                <div className="mt-3 flex flex-wrap gap-3 text-sm text-slate-300">
                  <span>Mode {report.verification_mode}</span>
                  <span>LLM {report.provider_status.llm_provider}</span>
                  <span>Search {report.provider_status.search_provider}</span>
                  <span>{report.report_generation_mode}</span>
                </div>
              </div>

              <div className="mt-5 rounded-2xl border border-white/8 bg-black/20 p-4">
                <p className="text-xs uppercase tracking-[0.24em] text-slate-500">Scaling Engine</p>
                <div className="mt-3 flex flex-wrap gap-3 text-sm text-slate-300">
                  <span>{report.scaling.chunk_count} chunks</span>
                  <span>{report.scaling.batch_count} batches</span>
                  <span>{report.scaling.estimated_tokens} est. tokens</span>
                </div>
              </div>

              <div className="mt-5 rounded-2xl border border-white/8 bg-black/20 p-4">
                <p className="text-xs uppercase tracking-[0.24em] text-slate-500">Media Intel</p>
                <div className="mt-3 space-y-3">
                  {report.media_forensics.length === 0 && <p className="text-sm text-slate-500">No media was attached.</p>}
                  {report.media_forensics.map((item) => (
                    <div key={`${item.name}-${item.kind}`} className="rounded-2xl border border-white/8 bg-white/[0.03] p-3">
                      <div className="flex items-center justify-between gap-3">
                        <p className="text-sm font-medium text-white">{item.name}</p>
                        <span className="text-xs uppercase tracking-[0.22em] text-slate-400">{item.verdict}</span>
                      </div>
                      <p className="mt-2 text-sm text-slate-300">{item.notes}</p>
                      {(item.text_recovery_mode || item.ocr_confidence || item.media_type) && (
                        <div className="mt-2 flex flex-wrap gap-2 text-xs text-slate-400">
                          {item.media_type && <span>{item.media_type}</span>}
                          {item.text_recovery_mode && <span>{item.text_recovery_mode}</span>}
                          {typeof item.ocr_confidence === "number" && item.ocr_confidence > 0 && (
                            <span>OCR {Math.round(item.ocr_confidence)}%</span>
                          )}
                          {item.vision_used && <Badge label="Vision assist" tone="cyan" />}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>

              {report.video_intel.length > 0 && (
                <div className="mt-5 rounded-2xl border border-white/8 bg-black/20 p-4">
                  <p className="text-xs uppercase tracking-[0.24em] text-slate-500">Video Provenance</p>
                  <div className="mt-3 space-y-3">
                    {report.video_intel.map((item) => (
                      <div key={item.video_source_url} className="rounded-2xl border border-white/8 bg-white/[0.03] p-3">
                        <div className="flex flex-wrap items-center justify-between gap-3">
                          <p className="text-sm font-medium text-white">{item.video_title || item.video_source_url}</p>
                          <span className="text-xs uppercase tracking-[0.22em] text-slate-400">
                            {item.transcript_available ? "Transcript Ready" : "Transcript Missing"}
                          </span>
                        </div>
                        <div className="mt-2 flex flex-wrap gap-2 text-xs text-slate-400">
                          <span>{item.video_platform}</span>
                          <span>{item.video_claim_origin}</span>
                          {item.transcript_language && <span>{item.transcript_language}</span>}
                        </div>
                        {item.extraction_notes.length > 0 && <p className="mt-2 text-sm text-slate-300">{item.extraction_notes.join(" ")}</p>}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>

          <StoryPanel jobId={jobId} report={report} />

          <div className="rounded-3xl border border-slate-800 bg-[linear-gradient(180deg,rgba(10,18,34,0.96),rgba(2,6,23,0.98))] p-5">
            <p className="text-xs uppercase tracking-[0.3em] text-slate-500">Correction Center</p>
            <div className="mt-3 flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
              <div>
                <h3 className="text-lg font-semibold text-white">Corrected Article And Evidence</h3>
                <p className="mt-2 max-w-3xl text-sm leading-7 text-slate-300">
                  Generate one corrected article for the full investigation, with verified corrections and evidence URLs,
                  whether the case started from text, a URL, image, screenshot, audio, or video.
                </p>
              </div>
              <button
                type="button"
                onClick={handleOpenDebunk}
                disabled={!jobId || debunkLoading}
                className="rounded-full border border-cyan-300/30 bg-cyan-300/10 px-5 py-3 text-sm font-semibold text-cyan-100 transition hover:bg-cyan-300/16 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {debunkLoading ? "Generating Corrected Article..." : "Get Correct Article With Evidence"}
              </button>
            </div>
            {debunkError && <p className="mt-3 text-sm text-rose-300">{debunkError}</p>}
          </div>
        </>
      )}

      {debunkData && (
        <DebunkArsenalModal
          data={debunkData}
          report={report}
          isOpen={debunkOpen}
          onClose={() => setDebunkOpen(false)}
        />
      )}
    </div>
  );
}

function Badge({ label, tone }: { label: string; tone: "emerald" | "cyan" | "amber" | "rose" }) {
  const palette = {
    emerald: "border-emerald-300/20 bg-emerald-300/10 text-emerald-100",
    cyan: "border-cyan-300/20 bg-cyan-300/10 text-cyan-100",
    amber: "border-amber-300/20 bg-amber-300/10 text-amber-100",
    rose: "border-rose-300/20 bg-rose-300/10 text-rose-100",
  }[tone];

  return <span className={`rounded-full border px-2 py-1 ${palette}`}>{label}</span>;
}

function CorrectionPanel({ verdict }: { verdict: ClaimVerdict }) {
  const [open, setOpen] = useState(false);

  const shouldShow = verdict.verdict === "FALSE" || verdict.verdict === "PARTIALLY TRUE";
  if (!shouldShow) {
    return null;
  }

  const correction =
    verdict.surgery?.corrected?.trim() ||
    verdict.decision_reason?.trim() ||
    "The original claim is not supported strongly enough. Use the linked evidence below for the best-supported correction.";

  const evidenceLinks = Array.from(
    new Map(
      verdict.sources
        .filter((source) => Boolean(source.url))
        .map((source) => [source.url, source]),
    ).values(),
  ).slice(0, 4);

  return (
    <div className="mt-4 rounded-2xl border border-cyan-300/12 bg-cyan-300/[0.04] p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-xs uppercase tracking-[0.24em] text-cyan-200/65">Correction Assist</p>
          <p className="mt-1 text-sm text-slate-300">Reveal the best-supported correction and the source URLs behind it.</p>
        </div>
        <button
          type="button"
          onClick={() => setOpen((current) => !current)}
          className="rounded-full border border-cyan-300/30 bg-cyan-300/10 px-4 py-2 text-xs font-semibold uppercase tracking-[0.2em] text-cyan-100 transition hover:bg-cyan-300/16"
        >
          {open ? "Hide Correction" : "Show Correct Info"}
        </button>
      </div>

      {open && (
        <div className="mt-4 space-y-4">
          <div className="rounded-2xl border border-white/8 bg-slate-950/65 p-4">
            <p className="text-xs uppercase tracking-[0.22em] text-slate-500">Corrected Information</p>
            <p className="mt-2 text-sm leading-6 text-white">{correction}</p>
          </div>

          <div className="rounded-2xl border border-white/8 bg-slate-950/65 p-4">
            <p className="text-xs uppercase tracking-[0.22em] text-slate-500">Evidence URLs</p>
            <div className="mt-3 space-y-3">
              {evidenceLinks.length === 0 && (
                <p className="text-sm text-slate-400">No evidence URL is available for this correction yet.</p>
              )}
              {evidenceLinks.map((source) => (
                <a
                  key={source.url}
                  href={source.url}
                  target="_blank"
                  rel="noreferrer"
                  className="block rounded-2xl border border-white/8 bg-white/[0.03] p-3 transition hover:border-cyan-300/30 hover:bg-cyan-300/[0.05]"
                >
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <p className="text-sm font-medium text-white">{source.title || source.domain}</p>
                    <span className="text-xs uppercase tracking-[0.2em] text-slate-400">{source.stance}</span>
                  </div>
                  <p className="mt-2 break-all text-xs text-cyan-200">{source.url}</p>
                  {source.snippet && <p className="mt-2 text-sm leading-6 text-slate-300">{source.snippet}</p>}
                </a>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function StatCard({
  label,
  value,
  icon,
  tone,
}: {
  label: string;
  value: string;
  icon: React.ReactNode;
  tone: "emerald" | "cyan" | "amber" | "violet";
}) {
  const theme = {
    emerald: "border-emerald-300/20 bg-emerald-300/8 text-emerald-200",
    cyan: "border-cyan-300/20 bg-cyan-300/8 text-cyan-200",
    amber: "border-amber-300/20 bg-amber-300/8 text-amber-200",
    violet: "border-violet-300/20 bg-violet-300/8 text-violet-200",
  }[tone];

  return (
    <div className={`rounded-3xl border p-5 ${theme}`}>
      <div className="flex items-center justify-between">
        <p className="text-xs uppercase tracking-[0.3em]">{label}</p>
        {icon}
      </div>
      <p className="mt-4 text-3xl font-semibold text-white">{value}</p>
    </div>
  );
}

function MiniCard({ label, value, tone }: { label: string; value: string; tone: "emerald" | "rose" | "amber" | "slate" }) {
  const palette = {
    emerald: "border-emerald-300/20 bg-emerald-300/8",
    rose: "border-rose-300/20 bg-rose-300/8",
    amber: "border-amber-300/20 bg-amber-300/8",
    slate: "border-slate-300/20 bg-slate-300/8",
  }[tone];

  return (
    <div className={`rounded-2xl border p-4 ${palette}`}>
      <p className="text-xs uppercase tracking-[0.22em] text-slate-400">{label}</p>
      <p className="mt-2 text-2xl font-semibold text-white">{value}</p>
    </div>
  );
}

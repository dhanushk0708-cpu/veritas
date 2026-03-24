"use client";

import { Gauge, TimerReset, Zap } from "lucide-react";
import type { FullReport, StreamMessage } from "@/lib/api";

interface FastModeIndicatorProps {
  report: FullReport | null;
  messages: StreamMessage[];
}

export default function FastModeIndicator({ report, messages }: FastModeIndicatorProps) {
  const verifiedCount =
    report?.statistics.total_claims ??
    messages.filter((message) => message.category === "VERIFY" && message.message?.includes("->")).length;
  const elapsed = report?.fast_mode_stats.elapsed_seconds ?? 0;
  const sources = report?.fast_mode_stats.sources_found ?? 0;
  const mode = report?.verification_mode ?? "deep";
  const providerLabel = report?.provider_status?.llm_available
    ? `${report.provider_status.llm_provider} + ${report.provider_status.search_provider}`
    : `deterministic + ${report?.provider_status?.search_provider ?? "duckduckgo"}`;
  const targetLabel = mode === "fast" ? "Response target: 45 seconds" : mode === "balanced" ? "Balanced retrieval-first mode" : "Deep retrieval-first accuracy mode";
  const titleLabel = mode === "fast" ? "Fast Verify Mode" : mode === "balanced" ? "Balanced Verify Mode" : "Deep Verify Mode";

  return (
    <div className="rounded-3xl border border-emerald-400/20 bg-[linear-gradient(135deg,rgba(16,185,129,0.18),rgba(5,8,20,0.95))] p-5 shadow-[0_0_40px_rgba(16,185,129,0.12)]">
      <div className="flex items-center gap-3">
        <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-emerald-400/15 text-emerald-300">
          <Zap className="h-6 w-6" />
        </div>
        <div>
          <p className="text-xs uppercase tracking-[0.3em] text-emerald-200/70">{titleLabel}</p>
          <h3 className="text-lg font-semibold text-white">{targetLabel}</h3>
        </div>
      </div>

      <div className="mt-4 grid gap-3 md:grid-cols-3">
        <Metric icon={<TimerReset className="h-4 w-4" />} label="Elapsed" value={`${elapsed || 0}s`} />
        <Metric icon={<Gauge className="h-4 w-4" />} label="Claims verified" value={`${verifiedCount}`} />
        <Metric icon={<Zap className="h-4 w-4" />} label="Sources found" value={`${sources}`} />
      </div>

      <div className="mt-4 rounded-2xl border border-white/10 bg-slate-950/60 px-4 py-3">
        <p className="text-[11px] uppercase tracking-[0.24em] text-slate-400">Provider path</p>
        <p className="mt-1 text-sm text-white">{providerLabel}</p>
        <p className="mt-1 text-xs text-slate-400">
          {report?.report_generation_mode === "structured+llm" ? "Structured verdict + LLM summary polish" : "Structured verdict + deterministic summary"}
        </p>
      </div>

      <div className="mt-4 h-2 overflow-hidden rounded-full bg-white/10">
        <div
          className="h-full rounded-full bg-gradient-to-r from-emerald-300 via-cyan-300 to-blue-400 transition-all duration-700"
          style={{ width: `${Math.min(((elapsed || 0) / (mode === "fast" ? 45 : 60)) * 100, 100)}%` }}
        />
      </div>
    </div>
  );
}

function Metric({ icon, label, value }: { icon: React.ReactNode; label: string; value: string }) {
  return (
    <div className="rounded-2xl border border-white/10 bg-slate-950/60 p-3">
      <div className="flex items-center gap-2 text-xs uppercase tracking-[0.25em] text-slate-400">
        {icon}
        {label}
      </div>
      <p className="mt-2 text-2xl font-semibold text-white">{value}</p>
    </div>
  );
}

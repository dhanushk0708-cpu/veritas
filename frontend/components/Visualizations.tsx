"use client";
import React from "react";
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip,
  RadarChart, Radar, PolarGrid, PolarAngleAxis, PolarRadiusAxis,
  ResponsiveContainer, ReferenceLine, Area, AreaChart,
} from "recharts";
import type { BayesianUpdate, Claim, ClaimVerdict, CognitiveBias } from "@/lib/api";
import { verdictColor } from "@/lib/api";

// ═══════════════════════════════════════════════════════════════════════════════
// 1. Bayesian Gauge — probability trail per claim
// ═══════════════════════════════════════════════════════════════════════════════

export function BayesianGauge({ trail }: { trail: BayesianUpdate[] }) {
  if (!trail || trail.length === 0) return <div className="text-gray-500 text-xs">No data</div>;

  const data = [
    { name: "Prior", value: 50 },
    ...trail.map((u) => ({
      name: u.source?.substring(0, 15) || "?",
      value: Math.round(u.posterior * 100),
      stance: u.stance,
      authority: u.authority,
    })),
  ];

  return (
    <ResponsiveContainer width="100%" height={200}>
      <AreaChart data={data} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
        <defs>
          <linearGradient id="bayesGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor="#3b82f6" stopOpacity={0.3} />
            <stop offset="95%" stopColor="#3b82f6" stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
        <XAxis dataKey="name" tick={{ fontSize: 10, fill: "#9ca3af" }} />
        <YAxis domain={[0, 100]} tick={{ fontSize: 10, fill: "#9ca3af" }} />
        <ReferenceLine y={80} stroke="#22c55e" strokeDasharray="3 3" label="" />
        <ReferenceLine y={40} stroke="#ef4444" strokeDasharray="3 3" label="" />
        <Tooltip
          contentStyle={{ background: "#1f2937", border: "1px solid #374151", borderRadius: 8, fontSize: 12 }}
          formatter={(val: number) => [`${val}%`, "Confidence"]}
        />
        <Area type="monotone" dataKey="value" stroke="#3b82f6" fill="url(#bayesGrad)" strokeWidth={2} />
      </AreaChart>
    </ResponsiveContainer>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// 2. Dependency Graph — CSS tree layout
// ═══════════════════════════════════════════════════════════════════════════════

export function DependencyGraph({
  claims,
  verdicts,
}: {
  claims: Claim[];
  verdicts: ClaimVerdict[];
}) {
  if (!claims || claims.length === 0) return null;

  const verdictMap: Record<number, ClaimVerdict> = {};
  verdicts.forEach((v) => {
    verdictMap[v.claim.id] = v;
  });

  const roots = claims.filter((c) => !c.depends_on || c.depends_on.length === 0);
  const dependents = claims.filter((c) => c.depends_on && c.depends_on.length > 0);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-3">
        {roots.map((c) => {
          const v = verdictMap[c.id];
          const color = v ? verdictColor(v.verdict) : "#6b7280";
          return (
            <div
              key={c.id}
              className="px-3 py-2 rounded-lg border text-xs"
              style={{ borderColor: color, background: `${color}15` }}
            >
              <span className="font-bold">#{c.id}</span> {c.text.substring(0, 40)}...
            </div>
          );
        })}
      </div>
      {dependents.length > 0 && (
        <>
          <div className="flex items-center gap-2 text-gray-500 text-xs">
            <div className="flex-1 h-px bg-gray-700" />
            <span>depends on ↑</span>
            <div className="flex-1 h-px bg-gray-700" />
          </div>
          <div className="flex flex-wrap gap-3">
            {dependents.map((c) => {
              const v = verdictMap[c.id];
              const hasCascade = v?.cascade_warning;
              const color = v ? verdictColor(v.verdict) : "#6b7280";
              return (
                <div
                  key={c.id}
                  className={`px-3 py-2 rounded-lg border text-xs ${hasCascade ? "opacity-50 animate-pulse" : ""}`}
                  style={{ borderColor: color, background: `${color}15` }}
                >
                  <span className="font-bold">#{c.id}</span> {c.text.substring(0, 40)}...
                  <div className="text-[10px] text-gray-400 mt-1">
                    ↑ depends on #{c.depends_on.join(", #")}
                  </div>
                  {hasCascade && (
                    <div className="text-[10px] text-red-400 mt-1">⚠ CASCADE FAILURE</div>
                  )}
                </div>
              );
            })}
          </div>
        </>
      )}
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// 3. Manipulation Radar — cognitive bias spider chart
// ═══════════════════════════════════════════════════════════════════════════════

const ALL_BIAS_TYPES = [
  "Anchoring Bias", "Bandwagon Effect", "Appeal to Authority",
  "Cherry Picking", "False Dichotomy", "Weasel Words",
  "Emotional Appeal", "Confirmation Bias Exploitation",
];

export function ManipulationRadar({ biases }: { biases: CognitiveBias[] }) {
  const data = ALL_BIAS_TYPES.map((type) => {
    const found = biases.find(
      (b) => b.bias_type.toLowerCase().includes(type.toLowerCase().split(" ")[0])
    );
    return {
      subject: type.split(" ")[0],
      fullName: type,
      score: found ? found.score : 0,
    };
  });

  return (
    <ResponsiveContainer width="100%" height={280}>
      <RadarChart data={data}>
        <PolarGrid stroke="#374151" />
        <PolarAngleAxis dataKey="subject" tick={{ fontSize: 10, fill: "#9ca3af" }} />
        <PolarRadiusAxis angle={30} domain={[0, 10]} tick={{ fontSize: 9, fill: "#6b7280" }} />
        <Radar
          name="Manipulation"
          dataKey="score"
          stroke="#ef4444"
          fill="#ef4444"
          fillOpacity={0.25}
          strokeWidth={2}
        />
        <Tooltip
          contentStyle={{ background: "#1f2937", border: "1px solid #374151", borderRadius: 8, fontSize: 12 }}
          formatter={(val: number, name: string, props: any) => [
            `${val}/10`,
            props.payload.fullName,
          ]}
        />
      </RadarChart>
    </ResponsiveContainer>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// 4. Truth Timeline — temporal truth blocks
// ═══════════════════════════════════════════════════════════════════════════════

export function TruthTimeline({
  timeline,
}: {
  timeline: { period: string; status: string }[];
}) {
  if (!timeline || timeline.length === 0) return null;

  const statusColor = (s: string) => {
    const upper = s.toUpperCase();
    if (upper.includes("TRUE") && !upper.includes("NOT")) return "bg-green-500";
    if (upper.includes("FALSE") || upper.includes("OUTDATED")) return "bg-red-500";
    if (upper.includes("NOT YET")) return "bg-gray-600";
    return "bg-amber-500";
  };

  return (
    <div className="flex items-stretch gap-1 h-10 rounded overflow-hidden">
      {timeline.map((entry, i) => (
        <div
          key={i}
          className={`flex-1 flex items-center justify-center text-[10px] font-medium text-white px-2 ${statusColor(entry.status)}`}
          title={`${entry.period}: ${entry.status}`}
        >
          <div className="text-center leading-tight">
            <div className="truncate">{entry.period}</div>
            <div className="opacity-75 truncate">{entry.status}</div>
          </div>
        </div>
      ))}
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// 5. AI Heatmap — per-paragraph AI scores
// ═══════════════════════════════════════════════════════════════════════════════

export function AIHeatmap({
  paragraphScores,
}: {
  paragraphScores: { text_preview: string; ai_score: number; paragraph_index: number }[];
}) {
  if (!paragraphScores || paragraphScores.length === 0) return null;

  const getColor = (score: number) => {
    if (score >= 60) return "bg-red-500/30 border-red-500/50";
    if (score >= 40) return "bg-amber-500/20 border-amber-500/40";
    if (score >= 20) return "bg-yellow-500/10 border-yellow-500/30";
    return "bg-green-500/10 border-green-500/30";
  };

  return (
    <div className="space-y-1.5">
      {paragraphScores.map((p, i) => (
        <div
          key={i}
          className={`px-3 py-2 rounded border text-xs ${getColor(p.ai_score)}`}
        >
          <div className="flex justify-between items-center mb-1">
            <span className="text-gray-400">Paragraph {p.paragraph_index + 1}</span>
            <span
              className={`font-bold ${
                p.ai_score >= 60 ? "text-red-400" : p.ai_score >= 40 ? "text-amber-400" : "text-green-400"
              }`}
            >
              {p.ai_score}% AI
            </span>
          </div>
          <p className="text-gray-300 text-[11px] leading-relaxed">{p.text_preview}</p>
        </div>
      ))}
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// 6. Score Gauge — circular progress indicator
// ═══════════════════════════════════════════════════════════════════════════════

export function ScoreGauge({
  score,
  size = 120,
  label,
}: {
  score: number;
  size?: number;
  label?: string;
}) {
  const radius = (size - 12) / 2;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (score / 100) * circumference;
  const color = score >= 70 ? "#22c55e" : score >= 40 ? "#f59e0b" : "#ef4444";

  return (
    <div className="flex flex-col items-center">
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={radius} fill="none" stroke="#1f2937" strokeWidth={8} />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={color}
          strokeWidth={8}
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          className="gauge-circle"
        />
      </svg>
      <div className="relative -mt-[calc(50%+10px)] flex flex-col items-center justify-center" style={{ height: size }}>
        <span className="text-2xl font-bold" style={{ color }}>{Math.round(score)}%</span>
        {label && <span className="text-xs text-gray-400">{label}</span>}
      </div>
    </div>
  );
}
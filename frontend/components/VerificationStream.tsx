"use client";

import { Brain, Search, ShieldCheck, Swords, TerminalSquare } from "lucide-react";
import type { FullReport, StreamMessage } from "@/lib/api";

const DEFAULT_STEPS = [
  "[1/6] Extracting claims",
  "[2/6] Checking official sources",
  "[3/6] Cross-checking independent media",
  "[4/6] Looking for contradictory evidence",
  "[5/6] Compiling evidence wall",
  "[6/6] Finalizing report",
];

const STEP_MATCHERS: Array<[string, string[]]> = [
  ["Extracting claims", ["EXTRACT", "FAST", "SCALE"]],
  ["Checking official sources", ["SEARCH", "SOURCE"]],
  ["Cross-checking independent media", ["SEARCH", "SOURCE"]],
  ["Looking for contradictory evidence", ["VERIFY", "AI", "BIAS"]],
  ["Compiling evidence wall", ["MEDIA", "BATTLE"]],
  ["Finalizing report", ["REPORT"]],
];

interface VerificationStreamProps {
  messages: StreamMessage[];
  report: FullReport | null;
}

export default function VerificationStream({ messages, report }: VerificationStreamProps) {
  const steps = report?.transparency_steps ?? DEFAULT_STEPS;

  return (
    <div className="grid gap-4 lg:grid-cols-[0.95fr_1.05fr]">
      <div className="rounded-3xl border border-slate-800 bg-slate-950/80 p-5">
        <div className="flex items-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-cyan-400/10 text-cyan-300">
            <ShieldCheck className="h-6 w-6" />
          </div>
          <div>
            <p className="text-xs uppercase tracking-[0.3em] text-slate-500">Transparent Verification</p>
            <h3 className="text-lg font-semibold text-white">Live operation ladder</h3>
          </div>
        </div>

        <div className="mt-5 space-y-3">
          {steps.map((step, index) => {
            const matcher = STEP_MATCHERS[index]?.[1] || [];
            const active = messages.some((message) => matcher.includes(message.category || ""));
            return (
              <div
                key={step}
                className={`rounded-2xl border px-4 py-3 transition ${
                  active
                    ? "border-cyan-400/40 bg-cyan-400/8 text-cyan-100"
                    : "border-slate-800 bg-slate-900/70 text-slate-400"
                }`}
              >
                {step}
              </div>
            );
          })}
        </div>
      </div>

      <div className="rounded-3xl border border-slate-800 bg-slate-950/80 p-5">
        <div className="flex items-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-violet-400/10 text-violet-300">
            <TerminalSquare className="h-6 w-6" />
          </div>
          <div>
            <p className="text-xs uppercase tracking-[0.3em] text-slate-500">Verification Stream</p>
            <h3 className="text-lg font-semibold text-white">Live battle log</h3>
          </div>
        </div>

        <div className="terminal-stream mt-5 max-h-[25rem] space-y-2 overflow-y-auto rounded-2xl border border-slate-800 bg-black/50 p-4">
          {messages.length === 0 && <p className="text-slate-500">Waiting for the first transmission...</p>}
          {messages.map((message, index) => (
            <div key={`${message.timestamp}-${index}`} className="line-new flex gap-3 rounded-xl border border-white/5 bg-white/[0.02] px-3 py-2">
              <CategoryIcon category={message.category || ""} />
              <div className="min-w-0">
                <p className="text-[11px] uppercase tracking-[0.24em] text-slate-500">{message.category || "SYSTEM"}</p>
                <p className="mt-1 text-sm text-slate-200">{message.message}</p>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function CategoryIcon({ category }: { category: string }) {
  if (category === "SEARCH" || category === "SOURCE") {
    return <Search className="mt-0.5 h-4 w-4 shrink-0 text-cyan-300" />;
  }
  if (category === "BATTLE") {
    return <Swords className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" />;
  }
  return <Brain className="mt-0.5 h-4 w-4 shrink-0 text-violet-300" />;
}

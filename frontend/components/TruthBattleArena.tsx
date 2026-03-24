"use client";

import { Scale, Swords } from "lucide-react";
import { verdictColor, type TruthBattle } from "@/lib/api";

interface TruthBattleArenaProps {
  battles: TruthBattle[];
}

export default function TruthBattleArena({ battles }: TruthBattleArenaProps) {
  const battle = battles[0];

  return (
    <div className="rounded-3xl border border-rose-400/20 bg-[radial-gradient(circle_at_top,rgba(244,63,94,0.16),transparent_48%),linear-gradient(180deg,rgba(2,6,23,0.98),rgba(15,23,42,0.98))] p-5">
      <div className="flex items-center gap-3">
        <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-rose-400/10 text-rose-300">
          <Swords className="h-6 w-6" />
        </div>
        <div>
          <p className="text-xs uppercase tracking-[0.3em] text-rose-100/50">Truth Battle Arena</p>
          <h3 className="text-lg font-semibold text-white">Argument by argument</h3>
        </div>
      </div>

      {!battle && <p className="mt-6 text-sm text-slate-400">Truth battles activate once evidence arrives.</p>}

      {battle && (
        <div className="mt-5">
          <div className="rounded-2xl border border-white/8 bg-black/25 p-4">
            <p className="text-xs uppercase tracking-[0.24em] text-slate-500">Active Claim</p>
            <p className="mt-2 text-sm text-white">{battle.claim_text}</p>
            <div className="mt-4 flex items-center justify-between text-xs uppercase tracking-[0.22em] text-slate-400">
              <span>Winner: {battle.winner}</span>
              <span style={{ color: verdictColor(battle.verdict) }}>{battle.verdict}</span>
            </div>
            <div className="mt-3 h-2 overflow-hidden rounded-full bg-white/10">
              <div
                className="h-full rounded-full transition-all duration-700"
                style={{
                  width: `${battle.final_confidence * 100}%`,
                  background: `linear-gradient(90deg, ${verdictColor(battle.verdict)}, #38bdf8)`,
                }}
              />
            </div>
          </div>

          <div className="mt-4 space-y-3">
            {battle.rounds.map((round) => (
              <div key={round.round} className="rounded-2xl border border-white/8 bg-slate-950/60 p-4">
                <div className="mb-3 flex items-center justify-between">
                  <p className="text-xs uppercase tracking-[0.26em] text-slate-500">Round {round.round}</p>
                  <div className="flex items-center gap-2 text-xs text-slate-400">
                    <Scale className="h-4 w-4" />
                    Confidence {Math.round(round.confidence_after_round * 100)}%
                  </div>
                </div>

                <SpeechBubble
                  accent="rose"
                  title={`${round.prosecutor.name} • ${round.prosecutor.title}`}
                  text={round.prosecutor.argument}
                />
                <SpeechBubble
                  accent="cyan"
                  title={`${round.defender.name} • ${round.defender.title}`}
                  text={round.defender.argument}
                />
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function SpeechBubble({ title, text, accent }: { title: string; text: string; accent: "rose" | "cyan" }) {
  const tone = accent === "rose" ? "border-rose-300/20 bg-rose-300/5 text-rose-100" : "border-cyan-300/20 bg-cyan-300/5 text-cyan-100";
  return (
    <div className={`mb-3 rounded-2xl border p-3 ${tone}`}>
      <p className="text-[11px] uppercase tracking-[0.22em] opacity-70">{title}</p>
      <p className="mt-2 text-sm leading-6">{text}</p>
    </div>
  );
}

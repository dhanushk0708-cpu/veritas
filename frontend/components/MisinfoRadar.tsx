"use client";

import { AlertTriangle, Flame, Radar } from "lucide-react";
import type { RadarItem } from "@/lib/api";

interface MisinfoRadarProps {
  items: RadarItem[];
  loading?: boolean;
}

export default function MisinfoRadar({ items, loading = false }: MisinfoRadarProps) {
  return (
    <div className="rounded-3xl border border-amber-400/20 bg-[radial-gradient(circle_at_top,rgba(251,191,36,0.18),transparent_55%),linear-gradient(180deg,rgba(15,23,42,0.98),rgba(2,6,23,0.98))] p-5">
      <div className="flex items-center gap-3">
        <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-amber-400/10 text-amber-300">
          <Radar className="h-6 w-6" />
        </div>
        <div>
          <p className="text-xs uppercase tracking-[0.3em] text-amber-100/50">Live Misinfo Radar</p>
          <h3 className="text-lg font-semibold text-white">Emerging threat board</h3>
        </div>
      </div>

      <div className="mt-5 space-y-3">
        {loading && <p className="text-sm text-slate-400">Scanning live misinformation fronts...</p>}
        {!loading && items.length === 0 && <p className="text-sm text-slate-400">Radar is quiet right now.</p>}
        {items.map((item) => (
          <a
            key={item.id}
            href={item.source_url}
            target="_blank"
            rel="noreferrer"
            className="group block rounded-2xl border border-white/8 bg-white/[0.03] p-4 transition hover:border-amber-300/30 hover:bg-white/[0.06]"
          >
            <div className="flex items-start gap-3">
              <div className="mt-1 text-amber-300">
                {item.risk_score >= 75 ? <Flame className="h-4 w-4" /> : <AlertTriangle className="h-4 w-4" />}
              </div>
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium text-white group-hover:text-amber-100">{item.claim}</p>
                <div className="mt-2 flex flex-wrap gap-2 text-[11px] uppercase tracking-[0.22em] text-slate-400">
                  <span>{item.sector}</span>
                  <span>Risk {item.risk_score}</span>
                  <span>{item.source || "unknown source"}</span>
                </div>
                <div className="mt-3 flex flex-wrap gap-2">
                  {item.signals.map((signal) => (
                    <span key={signal} className="rounded-full border border-amber-300/20 bg-amber-300/10 px-2 py-1 text-xs text-amber-100/90">
                      {signal}
                    </span>
                  ))}
                </div>
              </div>
            </div>
          </a>
        ))}
      </div>
    </div>
  );
}

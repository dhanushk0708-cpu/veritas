"use client";
import React, { useState, useRef } from "react";
import { X, Download, Copy, Check, Shield, Search, Swords } from "lucide-react";
import type { TruthShieldReport, DeepAutopsyReport, DebunkPackage, FullReport } from "@/lib/api";

// ═══════════════════════════════════════════════════════════════════════════════
// Shared Modal Shell
// ═══════════════════════════════════════════════════════════════════════════════

function ModalShell({
  isOpen,
  onClose,
  title,
  icon,
  children,
}: {
  isOpen: boolean;
  onClose: () => void;
  title: string;
  icon: React.ReactNode;
  children: React.ReactNode;
}) {
  if (!isOpen) return null;
  return (
    <div className="fixed inset-0 z-50 modal-overlay flex items-start justify-center p-4 pt-12 overflow-y-auto">
      <div className="bg-gray-900 border border-gray-700 rounded-2xl w-full max-w-4xl shadow-2xl animate-slide-up mb-12">
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-800">
          <h2 className="text-lg font-bold flex items-center gap-2">
            {icon} {title}
          </h2>
          <button onClick={onClose} className="p-1 hover:bg-gray-800 rounded-lg transition">
            <X className="w-5 h-5" />
          </button>
        </div>
        <div className="p-6 max-h-[75vh] overflow-y-auto">{children}</div>
      </div>
    </div>
  );
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  const handleCopy = () => {
    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };
  return (
    <button onClick={handleCopy} className="text-xs text-blue-400 hover:text-blue-300 flex items-center gap-1">
      {copied ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
      {copied ? "Copied" : "Copy"}
    </button>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// 1. Truth Shield Modal
// ═══════════════════════════════════════════════════════════════════════════════

export function TruthShieldModal({
  data,
  isOpen,
  onClose,
}: {
  data: TruthShieldReport;
  isOpen: boolean;
  onClose: () => void;
}) {
  const riskKeys = ["financial", "health", "social", "legal", "emotional"] as const;
  const riskColors: Record<string, string> = {
    financial: "bg-emerald-500", health: "bg-red-500",
    social: "bg-blue-500", legal: "bg-purple-500", emotional: "bg-amber-500",
  };

  return (
    <ModalShell isOpen={isOpen} onClose={onClose} title="Truth Shield" icon={<Shield className="w-5 h-5 text-blue-400" />}>
      {/* Risk Matrix */}
      <div className="mb-8">
        <h3 className="text-sm font-semibold mb-4 uppercase tracking-wide text-gray-400">Risk Matrix</h3>
        <div className="space-y-3">
          {riskKeys.map((key) => {
            const val = data.risk_matrix[key] || 0;
            return (
              <div key={key}>
                <div className="flex justify-between text-xs mb-1">
                  <span className="capitalize text-gray-300">{key} Risk</span>
                  <span className="text-gray-400">{val}/10</span>
                </div>
                <div className="h-2 bg-gray-800 rounded-full overflow-hidden">
                  <div className={`h-full rounded-full ${riskColors[key]}`} style={{ width: `${val * 10}%` }} />
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Do / Don't */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-8">
        <div>
          <h3 className="text-sm font-semibold mb-3 text-green-400">✅ DO</h3>
          <ul className="space-y-2">
            {data.do_list.map((item, i) => (
              <li key={i} className="text-xs text-gray-300 flex items-start gap-2">
                <span className="text-green-400 mt-0.5">•</span> {item}
              </li>
            ))}
          </ul>
        </div>
        <div>
          <h3 className="text-sm font-semibold mb-3 text-red-400">❌ DON&apos;T</h3>
          <ul className="space-y-2">
            {data.dont_list.map((item, i) => (
              <li key={i} className="text-xs text-gray-300 flex items-start gap-2">
                <span className="text-red-400 mt-0.5">•</span> {item}
              </li>
            ))}
          </ul>
        </div>
      </div>

      {/* Role Advice */}
      {data.role_advice && Object.keys(data.role_advice).length > 0 && (
        <div className="mb-8">
          <h3 className="text-sm font-semibold mb-3 uppercase tracking-wide text-gray-400">Role-Specific Advice</h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {Object.entries(data.role_advice).map(([role, advice]) => (
              <div key={role} className="bg-gray-800/50 border border-gray-700 rounded-lg p-3">
                <h4 className="text-xs font-bold capitalize text-blue-300 mb-1">{role}</h4>
                <p className="text-xs text-gray-300">{advice}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Vaccination Questions */}
      {data.vaccination_questions.length > 0 && (
        <div>
          <h3 className="text-sm font-semibold mb-3 uppercase tracking-wide text-gray-400">
            🛡️ Misinformation Vaccination
          </h3>
          <ol className="space-y-2">
            {data.vaccination_questions.map((q, i) => (
              <li key={i} className="text-xs text-gray-300 flex items-start gap-2">
                <span className="text-amber-400 font-bold">{i + 1}.</span> {q}
              </li>
            ))}
          </ol>
        </div>
      )}

      <div className="mt-6 flex justify-end">
        <button onClick={() => window.print()} className="px-4 py-2 bg-gray-700 hover:bg-gray-600 rounded-lg text-xs transition">
          <Download className="w-3 h-3 inline mr-1" /> Print / PDF
        </button>
      </div>
    </ModalShell>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// 2. Deep Autopsy Modal
// ═══════════════════════════════════════════════════════════════════════════════

export function DeepAutopsyModal({
  data,
  isOpen,
  onClose,
}: {
  data: DeepAutopsyReport;
  isOpen: boolean;
  onClose: () => void;
}) {
  return (
    <ModalShell isOpen={isOpen} onClose={onClose} title="Deep Autopsy" icon={<Search className="w-5 h-5 text-purple-400" />}>
      {/* Publisher Profile */}
      {data.publisher && (
        <div className="mb-8">
          <h3 className="text-sm font-semibold mb-3 uppercase tracking-wide text-gray-400">Publisher Profile</h3>
          <div className="bg-gray-800/50 border border-gray-700 rounded-lg p-4 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-gray-200 font-medium">{data.publisher.domain}</span>
              <span className={`px-2 py-0.5 rounded text-xs font-bold ${
                data.publisher.trust_score >= 70 ? "bg-green-500/20 text-green-400" :
                data.publisher.trust_score >= 40 ? "bg-amber-500/20 text-amber-400" :
                "bg-red-500/20 text-red-400"
              }`}>
                Trust: {data.publisher.trust_score}/100
              </span>
            </div>
            <div className="text-xs text-gray-400 space-y-1">
              <p>Classification: {data.publisher.classification}</p>
              {data.publisher.domain_age_days != null && <p>Domain age: {data.publisher.domain_age_days} days</p>}
              {data.publisher.registrar && <p>Registrar: {data.publisher.registrar}</p>}
              {data.publisher.mimics_domain && (
                <p className="text-red-400">⚠ Mimics: {data.publisher.mimics_domain}</p>
              )}
            </div>
            {data.publisher.red_flags && data.publisher.red_flags.length > 0 && (
              <div className="space-y-1">
                <span className="text-xs text-red-400 font-semibold">Red Flags:</span>
                {data.publisher.red_flags.map((rf: string, i: number) => (
                  <div key={i} className="text-xs text-red-300 flex items-start gap-1">
                    <span>🚩</span> {rf}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Claim Origins */}
      {data.origins && data.origins.length > 0 && (
        <div className="mb-8">
          <h3 className="text-sm font-semibold mb-3 uppercase tracking-wide text-gray-400">Claim Origin Tracking</h3>
          <div className="space-y-3">
            {data.origins.map((origin: any, i: number) => (
              <div key={i} className="border border-gray-700 rounded-lg p-3 text-xs">
                <p className="text-gray-200 mb-2">&ldquo;{origin.claim_text?.substring(0, 80)}...&rdquo;</p>
                <p className="text-gray-400">Patient Zero: {origin.patient_zero_source || "Unknown"}</p>
                <p className="text-gray-400">Date: {origin.patient_zero_date || "Unknown"}</p>
                <p className="text-gray-400">Credibility: {(origin.credibility || 0).toFixed(2)}</p>
                {origin.spread_timeline && origin.spread_timeline.length > 0 && (
                  <div className="mt-2 pl-3 border-l-2 border-gray-700 space-y-1">
                    {origin.spread_timeline.map((entry: any, j: number) => (
                      <div key={j} className="text-[11px] text-gray-500">
                        {entry.date || "?"} — {entry.title?.substring(0, 50) || entry.source}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Copy Network */}
      {data.copy_network && (
        <div className="mb-8">
          <h3 className="text-sm font-semibold mb-3 uppercase tracking-wide text-gray-400">Copy-Paste Network</h3>
          <div className="bg-gray-800/50 border border-gray-700 rounded-lg p-4 text-xs space-y-2">
            <div className="flex gap-4">
              <span>Total sources: {data.copy_network.total_count}</span>
              <span>Independent: {data.copy_network.independent_count}</span>
              <span>Amplification: {data.copy_network.amplification_ratio}x</span>
            </div>
            {data.copy_network.circular_reporting && (
              <p className="text-red-400 font-bold">⚠ CIRCULAR REPORTING DETECTED</p>
            )}
          </div>
        </div>
      )}

      {/* Related Misinfo */}
      {data.related_misinfo && data.related_misinfo.length > 0 && (
        <div>
          <h3 className="text-sm font-semibold mb-3 uppercase tracking-wide text-gray-400">Related Misinformation Radar</h3>
          <div className="space-y-2">
            {data.related_misinfo.map((item: any, i: number) => (
              <div key={i} className="text-xs border border-gray-700 rounded p-2">
                <div className="flex justify-between">
                  <span className="text-gray-200">{item.claim}</span>
                  <span className={`px-1.5 py-0.5 rounded text-[10px] ${
                    item.danger_level === "high" ? "bg-red-500/20 text-red-400" :
                    item.danger_level === "medium" ? "bg-amber-500/20 text-amber-400" :
                    "bg-gray-500/20 text-gray-400"
                  }`}>{item.danger_level}</span>
                </div>
                <p className="text-gray-500 mt-1">{item.reasoning}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </ModalShell>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// 3. Debunk Arsenal Modal
// ═══════════════════════════════════════════════════════════════════════════════

export function DebunkArsenalModal({
  data,
  report,
  isOpen,
  onClose,
}: {
  data: DebunkPackage;
  report?: FullReport | null;
  isOpen: boolean;
  onClose: () => void;
}) {
  const [tab, setTab] = useState<"article" | "social" | "card" | "email">("article");
  const cardRef = useRef<HTMLDivElement>(null);

  const downloadCard = async () => {
    if (!cardRef.current) return;
    try {
      const html2canvas = (await import("html2canvas")).default;
      const canvas = await html2canvas(cardRef.current, { backgroundColor: "#111827" });
      const link = document.createElement("a");
      link.download = "veritas-truth-card.png";
      link.href = canvas.toDataURL();
      link.click();
    } catch (e) {
      console.error("Card export failed:", e);
    }
  };

  const tabs = [
    { key: "article", label: "Corrected Article" },
    { key: "social", label: "Social Media" },
    { key: "card", label: "Truth Card" },
    { key: "email", label: "Report Email" },
  ] as const;

  const evidenceLinks = report
    ? Array.from(
        new Map(
          report.verdicts
            .flatMap((verdict) =>
              verdict.sources.map((source) => ({
                ...source,
                claimText: verdict.claim.text,
              })),
            )
            .filter((source) => Boolean(source.url))
            .map((source) => [source.url, source]),
        ).values(),
      ).slice(0, 10)
    : [];

  return (
    <ModalShell isOpen={isOpen} onClose={onClose} title="Debunk Arsenal" icon={<Swords className="w-5 h-5 text-rose-400" />}>
      <div className="flex border-b border-gray-800 mb-6">
        {tabs.map((t) => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={`px-4 py-2 text-xs font-medium transition ${
              tab === t.key ? "text-blue-400 border-b-2 border-blue-400" : "text-gray-500 hover:text-gray-300"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === "article" && (
        <div className="space-y-4">
          <div className="flex justify-between items-center">
            <h4 className="text-sm font-semibold">Corrected Article</h4>
            <CopyButton text={data.corrected_article} />
          </div>
          <div className="bg-gray-800/50 border border-gray-700 rounded-lg p-4 text-sm text-gray-300 whitespace-pre-wrap max-h-96 overflow-y-auto">
            {data.corrected_article}
          </div>
          {data.changes_made.length > 0 && (
            <div>
              <h4 className="text-xs font-semibold text-gray-400 mb-2">Changes Made:</h4>
              <ul className="space-y-1">
                {data.changes_made.map((c, i) => (
                  <li key={i} className="text-xs text-gray-300 flex items-start gap-1">
                    <span className="text-blue-400">→</span> {c}
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div>
            <h4 className="text-sm font-semibold">Evidence URLs</h4>
            <div className="mt-3 space-y-3">
              {evidenceLinks.length === 0 && (
                <div className="bg-gray-800/50 border border-gray-700 rounded-lg p-4 text-sm text-gray-400">
                  No evidence URLs are available in this report yet.
                </div>
              )}
              {evidenceLinks.map((source) => (
                <a
                  key={source.url}
                  href={source.url}
                  target="_blank"
                  rel="noreferrer"
                  className="block rounded-lg border border-gray-700 bg-gray-800/50 p-4 transition hover:border-blue-500/40 hover:bg-gray-800"
                >
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <p className="text-sm font-medium text-gray-100">{source.title || source.domain}</p>
                    <span className="text-[10px] uppercase tracking-[0.2em] text-gray-400">{source.stance}</span>
                  </div>
                  <p className="mt-2 text-[11px] text-blue-300 break-all">{source.url}</p>
                  <p className="mt-2 text-xs text-gray-400">Relevant claim: {source.claimText}</p>
                  {source.snippet && <p className="mt-2 text-xs text-gray-300">{source.snippet}</p>}
                </a>
              ))}
            </div>
          </div>
        </div>
      )}

      {tab === "social" && (
        <div className="space-y-6">
          {/* Twitter Thread */}
          {data.twitter_thread.length > 0 && (
            <div>
              <div className="flex justify-between items-center mb-2">
                <h4 className="text-sm font-semibold">Twitter/X Thread</h4>
                <CopyButton text={data.twitter_thread.join("\n\n")} />
              </div>
              <div className="space-y-2">
                {data.twitter_thread.map((tweet, i) => (
                  <div key={i} className="bg-gray-800 border border-gray-700 rounded-lg p-3 text-xs text-gray-300">
                    <span className="text-blue-400 text-[10px]">{i + 1}/{data.twitter_thread.length}</span>
                    <p className="mt-1">{tweet}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* WhatsApp */}
          {data.whatsapp_forward && (
            <div>
              <div className="flex justify-between items-center mb-2">
                <h4 className="text-sm font-semibold">WhatsApp Forward</h4>
                <CopyButton text={data.whatsapp_forward} />
              </div>
              <div className="bg-green-900/20 border border-green-700/30 rounded-lg p-3 text-xs text-gray-300 whitespace-pre-wrap">
                {data.whatsapp_forward}
              </div>
            </div>
          )}

          {/* LinkedIn */}
          {data.linkedin_post && (
            <div>
              <div className="flex justify-between items-center mb-2">
                <h4 className="text-sm font-semibold">LinkedIn Post</h4>
                <CopyButton text={data.linkedin_post} />
              </div>
              <div className="bg-blue-900/20 border border-blue-700/30 rounded-lg p-3 text-xs text-gray-300 whitespace-pre-wrap">
                {data.linkedin_post}
              </div>
            </div>
          )}
        </div>
      )}

      {tab === "card" && (
        <div className="space-y-4">
          <div
            ref={cardRef}
            className="bg-gray-800 border border-gray-600 rounded-xl p-6 max-w-md mx-auto"
          >
            <div className="text-center mb-4">
              <h3 className="text-lg font-bold text-white">FACT CHECK</h3>
              <div className="w-12 h-0.5 bg-blue-500 mx-auto mt-2" />
            </div>
            <h4 className="text-sm text-gray-200 font-medium mb-3">
              {data.truth_card_data?.article_title || "Article"}
            </h4>
            <div className="flex justify-center gap-4 mb-4 text-xs">
              <span className="text-green-400">✅ {data.truth_card_data?.true_count || 0} True</span>
              <span className="text-red-400">❌ {data.truth_card_data?.false_count || 0} False</span>
              <span className="text-amber-400">⚠️ {data.truth_card_data?.partial_count || 0} Partial</span>
            </div>
            {data.truth_card_data?.key_correction && (
              <p className="text-xs text-gray-300 bg-gray-700/50 rounded p-2 mb-3">
                Key correction: {data.truth_card_data.key_correction}
              </p>
            )}
            <div className="text-center text-[10px] text-gray-500">
              Verified by {data.truth_card_data?.verified_by || "VERITAS AI"}
            </div>
          </div>
          <div className="text-center">
            <button
              onClick={downloadCard}
              className="px-4 py-2 bg-blue-600 hover:bg-blue-500 rounded-lg text-xs transition"
            >
              <Download className="w-3 h-3 inline mr-1" /> Download as PNG
            </button>
          </div>
        </div>
      )}

      {tab === "email" && data.report_email_template && (
        <div>
          <div className="flex justify-between items-center mb-2">
            <h4 className="text-sm font-semibold">Report Email Template</h4>
            <CopyButton text={data.report_email_template} />
          </div>
          <div className="bg-gray-800/50 border border-gray-700 rounded-lg p-4 text-xs text-gray-300 whitespace-pre-wrap max-h-96 overflow-y-auto">
            {data.report_email_template}
          </div>
        </div>
      )}
    </ModalShell>
  );
}

"use client";

import React, { useState, useCallback } from "react";
import {
  Shield, Search, Swords, Loader2, Send, Link, Mic, FileText, Languages, Globe,
} from "lucide-react";
import {
  startVerification, useVerificationStream, generateShield,
  generateAutopsy, generateDebunk, generateNarration, translateReport,
  type InputRequest, type TruthShieldReport, type DeepAutopsyReport, type DebunkPackage,
  SUPPORTED_LANGUAGES,
} from "@/lib/api";
import Dashboard from "@/components/Dashboard";
import LiveStream from "@/components/LiveStream";
import VoiceInput, { NarrateButton } from "@/components/VoiceInput";
import { TruthShieldModal, DeepAutopsyModal, DebunkArsenalModal } from "@/components/ActionModals";

type InputTab = "text" | "url" | "voice";

export default function HomePage() {
  // ── Input state ────────────────────────────────────────────────────────
  const [inputTab, setInputTab] = useState<InputTab>("text");
  const [textInput, setTextInput] = useState("");
  const [urlInput, setUrlInput] = useState("");
  const [voiceText, setVoiceText] = useState("");
  const [sourceLang, setSourceLang] = useState("auto");
  const [outputLang, setOutputLang] = useState("en");

  // ── Pipeline state ─────────────────────────────────────────────────────
  const [jobId, setJobId] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const { messages, report, isComplete, error } = useVerificationStream(jobId);

  // ── Action button state ────────────────────────────────────────────────
  const [shieldData, setShieldData] = useState<TruthShieldReport | null>(null);
  const [autopsyData, setAutopsyData] = useState<DeepAutopsyReport | null>(null);
  const [debunkData, setDebunkData] = useState<DebunkPackage | null>(null);
  const [shieldLoading, setShieldLoading] = useState(false);
  const [autopsyLoading, setAutopsyLoading] = useState(false);
  const [debunkLoading, setDebunkLoading] = useState(false);
  const [activeModal, setActiveModal] = useState<"shield" | "autopsy" | "debunk" | null>(null);

  // ── Narration + Translation state ──────────────────────────────────────
  const [narration, setNarration] = useState<string | null>(null);
  const [narrationLoading, setNarrationLoading] = useState(false);
  const [translatedReport, setTranslatedReport] = useState<any>(null);
  const [translateLoading, setTranslateLoading] = useState(false);

  // ── Submit handler ─────────────────────────────────────────────────────
  const handleSubmit = useCallback(async (overrideText?: string, overrideLang?: string) => {
    setSubmitError(null);
    setIsSubmitting(true);
    setShieldData(null);
    setAutopsyData(null);
    setDebunkData(null);
    setNarration(null);
    setTranslatedReport(null);

    const input: InputRequest = {
      output_language: outputLang,
    };

    if (overrideText) {
      input.voice_transcript = overrideText;
      input.source_language = overrideLang || "auto";
    } else if (inputTab === "text") {
      if (!textInput.trim()) { setIsSubmitting(false); return; }
      input.text = textInput.trim();
    } else if (inputTab === "url") {
      if (!urlInput.trim()) { setIsSubmitting(false); return; }
      input.url = urlInput.trim();
    } else {
      if (!voiceText.trim()) { setIsSubmitting(false); return; }
      input.voice_transcript = voiceText.trim();
      input.source_language = sourceLang;
    }

    try {
      const result = await startVerification(input);
      setJobId(result.job_id);
    } catch (err: any) {
      setSubmitError(err.message || "Failed to start verification");
    } finally {
      setIsSubmitting(false);
    }
  }, [inputTab, textInput, urlInput, voiceText, sourceLang, outputLang]);

  // ── Voice submit handler ───────────────────────────────────────────────
  const handleVoiceSubmit = useCallback((text: string, langCode: string) => {
    handleSubmit(text, langCode);
  }, [handleSubmit]);

  // ── Action handlers ────────────────────────────────────────────────────
  const handleShield = async () => {
    if (!jobId) return;
    setShieldLoading(true);
    try {
      const data = await generateShield(jobId);
      setShieldData(data);
      setActiveModal("shield");
    } catch (err) { console.error(err); }
    setShieldLoading(false);
  };

  const handleAutopsy = async () => {
    if (!jobId) return;
    setAutopsyLoading(true);
    try {
      const data = await generateAutopsy(jobId);
      setAutopsyData(data);
      setActiveModal("autopsy");
    } catch (err) { console.error(err); }
    setAutopsyLoading(false);
  };

  const handleDebunk = async () => {
    if (!jobId) return;
    setDebunkLoading(true);
    try {
      const data = await generateDebunk(jobId);
      setDebunkData(data);
      setActiveModal("debunk");
    } catch (err) { console.error(err); }
    setDebunkLoading(false);
  };

  const handleNarrate = async () => {
    if (!jobId) return;
    setNarrationLoading(true);
    try {
      const text = await generateNarration(jobId, outputLang);
      setNarration(text);
    } catch (err) { console.error(err); }
    setNarrationLoading(false);
  };

  const handleTranslateReport = async () => {
    if (!jobId || outputLang === "en") return;
    setTranslateLoading(true);
    try {
      const data = await translateReport(jobId, outputLang);
      setTranslatedReport(data);
    } catch (err) { console.error(err); }
    setTranslateLoading(false);
  };

  const isProcessing = jobId !== null && !isComplete;

  // ═════════════════════════════════════════════════════════════════════════
  return (
    <div className="min-h-screen">
      {/* Header */}
      <header className="border-b border-gray-800 bg-gray-950/80 backdrop-blur-sm sticky top-0 z-40">
        <div className="max-w-7xl mx-auto px-4 py-3 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 bg-blue-600 rounded-lg flex items-center justify-center font-bold text-sm">V</div>
            <div>
              <h1 className="text-lg font-bold tracking-tight">VERITAS</h1>
              <p className="text-[10px] text-gray-500 uppercase tracking-widest">Truth Warfare Engine</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            {/* Global output language selector */}
            <div className="flex items-center gap-1.5">
              <Globe className="w-3.5 h-3.5 text-gray-400" />
              <select
                value={outputLang}
                onChange={(e) => setOutputLang(e.target.value)}
                className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-xs focus:outline-none focus:border-blue-500"
              >
                {SUPPORTED_LANGUAGES.map((l) => (
                  <option key={l.code} value={l.code}>{l.name}</option>
                ))}
              </select>
            </div>
            <div className="text-xs text-gray-500">
              {isProcessing && (
                <span className="flex items-center gap-1 text-blue-400">
                  <Loader2 className="w-3 h-3 animate-spin" /> Processing
                </span>
              )}
              {isComplete && report && <span className="text-green-400">✓ Complete</span>}
            </div>
          </div>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-4 py-6 space-y-6">
        {/* Input Section */}
        {!jobId && (
          <div className="bg-gray-900 border border-gray-800 rounded-xl p-6 animate-fade-in">
            <h2 className="text-lg font-semibold mb-4">Verify a Claim</h2>

            {/* Tabs */}
            <div className="flex gap-1 mb-4 bg-gray-800 rounded-lg p-1 w-fit">
              {([
                { key: "text" as InputTab, icon: FileText, label: "Text" },
                { key: "url" as InputTab, icon: Link, label: "URL" },
                { key: "voice" as InputTab, icon: Mic, label: "Voice" },
              ]).map((t) => (
                <button
                  key={t.key}
                  onClick={() => setInputTab(t.key)}
                  className={`flex items-center gap-1.5 px-4 py-2 rounded-md text-sm transition ${
                    inputTab === t.key
                      ? "bg-blue-600 text-white"
                      : "text-gray-400 hover:text-gray-200"
                  }`}
                >
                  <t.icon className="w-4 h-4" /> {t.label}
                </button>
              ))}
            </div>

            {inputTab === "text" && (
              <textarea
                value={textInput}
                onChange={(e) => setTextInput(e.target.value)}
                placeholder="Paste an article, essay, paragraph, or claim to verify..."
                className="w-full h-40 bg-gray-800 border border-gray-700 rounded-lg p-4 text-sm text-gray-200 placeholder:text-gray-500 focus:outline-none focus:border-blue-500 resize-none"
              />
            )}
            {inputTab === "url" && (
              <input
                type="url"
                value={urlInput}
                onChange={(e) => setUrlInput(e.target.value)}
                placeholder="https://example.com/article"
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-3 text-sm text-gray-200 placeholder:text-gray-500 focus:outline-none focus:border-blue-500"
              />
            )}
            {inputTab === "voice" && (
              <VoiceInput
                onTranscript={(text, lang) => {
                  setVoiceText(text);
                  setSourceLang(lang);
                }}
                onSubmit={handleVoiceSubmit}
                outputLanguage={outputLang}
                onOutputLanguageChange={setOutputLang}
              />
            )}

            {submitError && <p className="text-red-400 text-sm mt-2">{submitError}</p>}

            {inputTab !== "voice" && (
              <button
                onClick={() => handleSubmit()}
                disabled={isSubmitting}
                className="mt-4 flex items-center gap-2 px-6 py-3 bg-blue-600 hover:bg-blue-500 disabled:bg-gray-700 disabled:cursor-not-allowed rounded-lg font-medium text-sm transition"
              >
                {isSubmitting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
                Verify
              </button>
            )}
          </div>
        )}

        {/* Processing / Results */}
        {jobId && (
          <>
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
              <div className="lg:col-span-2 bg-gray-900 border border-gray-800 rounded-xl overflow-hidden">
                <div className="px-4 py-2 border-b border-gray-800 flex items-center gap-2">
                  <div className={`w-2 h-2 rounded-full ${isComplete ? "bg-green-500" : "bg-blue-500 animate-pulse"}`} />
                  <span className="text-xs font-medium text-gray-400">Agent Stream</span>
                </div>
                <LiveStream messages={messages} isComplete={isComplete} />
              </div>

              <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
                <h3 className="text-sm font-semibold mb-3 text-gray-400">Quick Summary</h3>
                {report ? (
                  <div className="space-y-3">
                    <div className="text-center">
                      <div className={`text-4xl font-bold ${
                        report.overall_accuracy_score >= 70 ? "text-green-400" :
                        report.overall_accuracy_score >= 40 ? "text-amber-400" : "text-red-400"
                      }`}>
                        {Math.round(report.overall_accuracy_score)}%
                      </div>
                      <p className="text-xs text-gray-500">Accuracy Score</p>
                    </div>
                    <div className="grid grid-cols-2 gap-2 text-center text-xs">
                      <div className="bg-green-500/10 rounded p-2">
                        <div className="text-green-400 font-bold text-lg">{report.statistics?.true_count || 0}</div>
                        <div className="text-gray-500">True</div>
                      </div>
                      <div className="bg-red-500/10 rounded p-2">
                        <div className="text-red-400 font-bold text-lg">{report.statistics?.false_count || 0}</div>
                        <div className="text-gray-500">False</div>
                      </div>
                      <div className="bg-amber-500/10 rounded p-2">
                        <div className="text-amber-400 font-bold text-lg">{report.statistics?.partial_count || 0}</div>
                        <div className="text-gray-500">Partial</div>
                      </div>
                      <div className="bg-gray-500/10 rounded p-2">
                        <div className="text-gray-400 font-bold text-lg">{report.statistics?.unverifiable_count || 0}</div>
                        <div className="text-gray-500">Unknown</div>
                      </div>
                    </div>
                    <p className="text-xs text-gray-400">{report.summary}</p>
                    {report.detected_language && report.detected_language !== "en" && (
                      <div className="text-xs text-blue-400 flex items-center gap-1">
                        <Languages className="w-3 h-3" />
                        Source language: {report.detected_language}
                      </div>
                    )}
                  </div>
                ) : (
                  <div className="text-xs text-gray-500 space-y-2">
                    <p>Verification in progress...</p>
                    <p>{messages.length} steps completed</p>
                  </div>
                )}
              </div>
            </div>

            {error && (
              <div className="bg-red-500/10 border border-red-500/30 rounded-xl p-4 text-red-300 text-sm">
                ⚠ Error: {error}
              </div>
            )}

            {report && <Dashboard report={report} />}

            {/* Action Warfare Panel */}
            {report && isComplete && (
              <div className="bg-gray-900 border border-gray-800 rounded-xl p-6">
                <h3 className="text-lg font-semibold mb-4">Action Warfare Panel</h3>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                  <ActionButton onClick={handleShield} loading={shieldLoading}
                    icon={<Shield className="w-6 h-6" />} title="Truth Shield"
                    description="Protective intelligence with risk matrix" color="blue" />
                  <ActionButton onClick={handleAutopsy} loading={autopsyLoading}
                    icon={<Search className="w-6 h-6" />} title="Deep Autopsy"
                    description="Publisher forensics and origin tracking" color="purple" />
                  <ActionButton onClick={handleDebunk} loading={debunkLoading}
                    icon={<Swords className="w-6 h-6" />} title="Debunk Arsenal"
                    description="Social posts, truth card, corrected article" color="rose" />
                </div>

                {/* Voice narration + report translation */}
                <div className="mt-4 flex flex-wrap items-center gap-3 pt-4 border-t border-gray-800">
                  <button
                    onClick={handleNarrate}
                    disabled={narrationLoading}
                    className="flex items-center gap-2 px-4 py-2 bg-purple-600 hover:bg-purple-500 disabled:bg-gray-700 rounded-lg text-sm transition"
                  >
                    {narrationLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : "🎙️"}
                    Tell Me The Story {outputLang !== "en" ? `(${outputLang.toUpperCase()})` : ""}
                  </button>

                  {narration && <NarrateButton text={narration} lang={outputLang} />}

                  {outputLang !== "en" && (
                    <button
                      onClick={handleTranslateReport}
                      disabled={translateLoading}
                      className="flex items-center gap-2 px-4 py-2 bg-gray-700 hover:bg-gray-600 disabled:bg-gray-800 rounded-lg text-sm transition"
                    >
                      {translateLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Languages className="w-4 h-4" />}
                      Translate Report ({SUPPORTED_LANGUAGES.find((l) => l.code === outputLang)?.name})
                    </button>
                  )}
                </div>

                {/* Narration display */}
                {narration && (
                  <div className="mt-3 bg-gray-800/50 border border-gray-700 rounded-lg p-4 text-sm text-gray-300 leading-relaxed">
                    {narration}
                  </div>
                )}

                {/* Translated report display */}
                {translatedReport && (
                  <div className="mt-3 bg-blue-500/5 border border-blue-500/20 rounded-lg p-4 space-y-3">
                    <div className="flex items-center gap-2">
                      <Languages className="w-4 h-4 text-blue-400" />
                      <span className="text-sm font-medium text-blue-300">
                        Report in {translatedReport.language_name || translatedReport.language}
                      </span>
                    </div>
                    <p className="text-sm text-gray-300">{translatedReport.summary}</p>
                    {translatedReport.verdicts?.map((v: any, i: number) => (
                      <div key={i} className="text-xs border border-gray-700 rounded p-2">
                        <span className={`font-bold ${
                          v.verdict === "TRUE" ? "text-green-400" :
                          v.verdict === "FALSE" ? "text-red-400" :
                          v.verdict === "PARTIALLY TRUE" ? "text-amber-400" : "text-gray-400"
                        }`}>
                          {v.verdict}
                        </span>
                        <span className="text-gray-400 ml-2">({Math.round(v.confidence * 100)}%)</span>
                        <p className="text-gray-300 mt-1">{v.claim_text_translated}</p>
                        {v.correction_translated && (
                          <p className="text-green-300/80 mt-1 italic">→ {v.correction_translated}</p>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {isComplete && (
              <div className="text-center">
                <button
                  onClick={() => {
                    setJobId(null);
                    setShieldData(null);
                    setAutopsyData(null);
                    setDebunkData(null);
                    setNarration(null);
                    setTranslatedReport(null);
                  }}
                  className="px-6 py-2 bg-gray-800 hover:bg-gray-700 rounded-lg text-sm text-gray-300 transition"
                >
                  ← Start New Verification
                </button>
              </div>
            )}
          </>
        )}
      </main>

      {/* Modals */}
      {shieldData && (
        <TruthShieldModal data={shieldData} isOpen={activeModal === "shield"} onClose={() => setActiveModal(null)} />
      )}
      {autopsyData && (
        <DeepAutopsyModal data={autopsyData} isOpen={activeModal === "autopsy"} onClose={() => setActiveModal(null)} />
      )}
      {debunkData && (
        <DebunkArsenalModal data={debunkData} isOpen={activeModal === "debunk"} onClose={() => setActiveModal(null)} />
      )}
    </div>
  );
}

function ActionButton({
  onClick, loading, icon, title, description, color,
}: {
  onClick: () => void; loading: boolean; icon: React.ReactNode;
  title: string; description: string; color: "blue" | "purple" | "rose";
}) {
  const colorMap = {
    blue: "border-blue-500/30 hover:border-blue-500/60 hover:bg-blue-500/5",
    purple: "border-purple-500/30 hover:border-purple-500/60 hover:bg-purple-500/5",
    rose: "border-rose-500/30 hover:border-rose-500/60 hover:bg-rose-500/5",
  };
  const iconColorMap = { blue: "text-blue-400", purple: "text-purple-400", rose: "text-rose-400" };

  return (
    <button
      onClick={onClick} disabled={loading}
      className={`border rounded-xl p-5 text-left transition-all disabled:opacity-50 disabled:cursor-not-allowed ${colorMap[color]}`}
    >
      <div className={`mb-3 ${iconColorMap[color]}`}>
        {loading ? <Loader2 className="w-6 h-6 animate-spin" /> : icon}
      </div>
      <h4 className="font-semibold text-sm mb-1">{title}</h4>
      <p className="text-xs text-gray-500">{description}</p>
    </button>
  );
}
"use client";

import { startTransition, useState } from "react";
import { FileAudio, FileImage, FileText, Film, ImagePlus, Link2, Mic, Send, Timer, UploadCloud, Zap } from "lucide-react";
import type { AttachmentKind, InputRequest, MediaAttachment, VerificationMode } from "@/lib/api";
import { SUPPORTED_LANGUAGES } from "@/lib/api";
import VoiceInput from "@/components/VoiceInput";

type InputMode = "text" | "url" | "voice" | "image" | "screenshot" | "audio" | "video_url";

interface MultiInputHubProps {
  onSubmit: (payload: InputRequest) => Promise<void>;
  isSubmitting: boolean;
}

const MODES: Array<{ key: InputMode; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { key: "text", label: "Text", icon: FileText },
  { key: "url", label: "URL", icon: Link2 },
  { key: "voice", label: "Voice", icon: Mic },
  { key: "image", label: "Image", icon: FileImage },
  { key: "screenshot", label: "Screenshot", icon: ImagePlus },
  { key: "audio", label: "Audio", icon: FileAudio },
  { key: "video_url", label: "Video URL", icon: Film },
];

export default function MultiInputHub({ onSubmit, isSubmitting }: MultiInputHubProps) {
  const [mode, setMode] = useState<InputMode>("text");
  const [text, setText] = useState("");
  const [url, setUrl] = useState("");
  const [videoUrl, setVideoUrl] = useState("");
  const [voiceTranscript, setVoiceTranscript] = useState("");
  const [sourceLanguage, setSourceLanguage] = useState("auto");
  const [outputLanguage, setOutputLanguage] = useState("en");
  const [verificationMode, setVerificationMode] = useState<VerificationMode>("deep");
  const [attachments, setAttachments] = useState<MediaAttachment[]>([]);
  const [error, setError] = useState<string | null>(null);

  async function handleFiles(fileList: FileList | null, kind: AttachmentKind) {
    if (!fileList?.length) {
      return;
    }

    const files = Array.from(fileList);
    const nextItems = await Promise.all(
      files.map(
        (file) =>
          new Promise<MediaAttachment>((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () =>
              resolve({
                id: crypto.randomUUID(),
                kind,
                name: file.name,
                mime_type: file.type || "application/octet-stream",
                data: String(reader.result || ""),
                size: file.size,
              });
            reader.onerror = () => reject(new Error(`Unable to read ${file.name}`));
            reader.readAsDataURL(file);
          }),
      ),
    );

    startTransition(() => {
      setAttachments((current) => [...current, ...nextItems]);
    });
  }

  async function submitPayload(payloadOverride?: Partial<InputRequest>) {
    setError(null);

    const payload: InputRequest = {
      text: mode === "text" ? text.trim() : undefined,
      url: mode === "url" ? url.trim() : undefined,
      video_url: mode === "video_url" ? videoUrl.trim() : undefined,
      video_platform: mode === "video_url" ? "youtube" : undefined,
      voice_transcript: mode === "voice" ? voiceTranscript.trim() : undefined,
      source_language: sourceLanguage,
      output_language: outputLanguage,
      fast_mode: verificationMode === "fast",
      verification_mode: verificationMode,
      attachments,
      ...payloadOverride,
    };

    const hasInput =
      Boolean(payload.text) ||
      Boolean(payload.url) ||
      Boolean(payload.video_url) ||
      Boolean(payload.voice_transcript) ||
      Boolean(payload.attachments?.length);

    if (!hasInput) {
      setError("Load text, a URL, voice, or media before launching verification.");
      return;
    }

    await onSubmit(payload);
  }

  return (
    <div className="rounded-[2rem] border border-slate-800 bg-[radial-gradient(circle_at_top,rgba(248,250,252,0.08),transparent_36%),linear-gradient(180deg,rgba(2,6,23,0.98),rgba(15,23,42,0.98))] p-6 shadow-[0_32px_90px_rgba(2,6,23,0.6)]">
      <div className="flex flex-col gap-4 xl:flex-row xl:items-start xl:justify-between">
        <div>
          <p className="text-xs uppercase tracking-[0.4em] text-slate-500">Multi-Modal Input Hub</p>
          <h2 className="mt-2 text-2xl font-semibold text-white">Load the case from any angle</h2>
          <p className="mt-3 max-w-2xl text-sm leading-7 text-slate-300">
            Paste long narratives, pull a URL, verify a YouTube video, speak the claim, or upload screenshots and media evidence into the
            same verification command center.
          </p>
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <div className="rounded-2xl border border-white/10 bg-white/[0.03] p-3">
            <p className="text-[11px] uppercase tracking-[0.25em] text-slate-500">Accuracy Mode</p>
            <div className="mt-2 grid gap-2 sm:grid-cols-3">
              {(["fast", "balanced", "deep"] as VerificationMode[]).map((value) => (
                <TogglePill
                  key={value}
                  active={verificationMode === value}
                  icon={<Zap className="h-4 w-4" />}
                  label={value === "deep" ? "Deep" : value === "balanced" ? "Balanced" : "Fast"}
                  sublabel={value === "deep" ? "Max accuracy" : value === "balanced" ? "Hybrid" : "45s target"}
                  onClick={() => setVerificationMode(value)}
                />
              ))}
            </div>
          </div>
          <div className="rounded-2xl border border-white/10 bg-white/[0.03] p-3">
            <p className="text-[11px] uppercase tracking-[0.25em] text-slate-500">Output Language</p>
            <select
              value={outputLanguage}
              onChange={(event) => setOutputLanguage(event.target.value)}
              className="mt-2 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white outline-none"
            >
              {SUPPORTED_LANGUAGES.map((language) => (
                <option key={language.code} value={language.code}>
                  {language.name}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      <div className="mt-6 flex flex-wrap gap-2">
        {MODES.map((item) => (
          <button
            key={item.key}
            type="button"
            onClick={() => startTransition(() => setMode(item.key))}
            className={`flex items-center gap-2 rounded-full border px-4 py-2 text-sm transition ${
              mode === item.key
                ? "border-cyan-300/35 bg-cyan-300/10 text-cyan-100"
                : "border-slate-700 bg-slate-900/70 text-slate-400 hover:border-slate-500 hover:text-white"
            }`}
          >
            <item.icon className="h-4 w-4" />
            {item.label}
          </button>
        ))}
      </div>

      <div className="mt-6 grid gap-5 lg:grid-cols-[1.05fr_0.95fr]">
        <div className="rounded-3xl border border-white/10 bg-black/20 p-5">
          {mode === "text" && (
            <textarea
              value={text}
              onChange={(event) => setText(event.target.value)}
              placeholder="Paste a 10k-50k word article, narrative thread, or a set of claims. The scaling engine will batch and prioritise the most important assertions."
              className="h-72 w-full resize-none rounded-2xl border border-slate-700 bg-slate-950/85 p-4 text-sm leading-7 text-white outline-none placeholder:text-slate-500"
            />
          )}

          {mode === "url" && (
            <div className="space-y-4">
              <input
                value={url}
                onChange={(event) => setUrl(event.target.value)}
                placeholder="https://example.com/article-or-thread"
                className="w-full rounded-2xl border border-slate-700 bg-slate-950/85 px-4 py-4 text-sm text-white outline-none placeholder:text-slate-500"
              />
              <p className="text-sm text-slate-400">VERITAS will scrape the article, split large pages into chunks, and search evidence in parallel.</p>
            </div>
          )}

          {mode === "video_url" && (
            <div className="space-y-4">
              <input
                value={videoUrl}
                onChange={(event) => setVideoUrl(event.target.value)}
                placeholder="https://www.youtube.com/watch?v=..."
                className="w-full rounded-2xl border border-slate-700 bg-slate-950/85 px-4 py-4 text-sm text-white outline-none placeholder:text-slate-500"
              />
              <p className="text-sm text-slate-400">
                VERITAS will recover YouTube metadata and transcript when available, extract top claims, and verify the transcript instead of trusting the platform page itself.
              </p>
            </div>
          )}

          {mode === "voice" && (
            <VoiceInput
              onTranscript={(transcript, detected) => {
                setVoiceTranscript(transcript);
                setSourceLanguage(detected);
              }}
              onSubmit={async (transcript, detected) => {
                setVoiceTranscript(transcript);
                setSourceLanguage(detected);
                await submitPayload({
                  voice_transcript: transcript,
                  source_language: detected,
                });
              }}
              outputLanguage={outputLanguage}
              onOutputLanguageChange={setOutputLanguage}
            />
          )}

          {mode !== "text" && mode !== "url" && mode !== "voice" && mode !== "video_url" && (
            <label className="flex h-72 cursor-pointer flex-col items-center justify-center rounded-3xl border border-dashed border-cyan-300/25 bg-cyan-300/[0.04] p-6 text-center">
              <UploadCloud className="h-10 w-10 text-cyan-200" />
              <p className="mt-4 text-base font-medium text-white">Drop or select {mode} files</p>
              <p className="mt-2 max-w-md text-sm leading-6 text-slate-400">
                Screenshots and images go through hybrid OCR plus vision recovery. Audio is attached to the case file for analyst review.
              </p>
              <input
                type="file"
                accept={
                  mode === "image" || mode === "screenshot"
                    ? "image/*"
                    : mode === "audio"
                    ? "audio/*"
                    : "*/*"
                }
                multiple
                onChange={(event) =>
                  handleFiles(
                    event.target.files,
                    mode === "image" || mode === "screenshot" ? mode : "audio",
                  )
                }
                className="hidden"
              />
            </label>
          )}
        </div>

        <div className="space-y-4">
          <div className="rounded-3xl border border-white/10 bg-black/20 p-5">
            <div className="flex items-center gap-2 text-sm font-medium text-white">
              <Timer className="h-4 w-4 text-cyan-300" />
              Transparent loadout
            </div>
            <div className="mt-4 space-y-3 text-sm text-slate-300">
              <p>[1/6] Extracting claims</p>
              <p>[2/6] Checking official sources</p>
              <p>[3/6] Cross-checking independent media</p>
              <p>[4/6] Looking for contradictory evidence</p>
              <p>[5/6] Compiling evidence wall</p>
              <p>[6/6] Finalizing report</p>
            </div>
          </div>

          <div className="rounded-3xl border border-white/10 bg-black/20 p-5">
            <p className="text-xs uppercase tracking-[0.25em] text-slate-500">Attached Media</p>
            <div className="mt-4 space-y-3">
              {attachments.length === 0 && <p className="text-sm text-slate-500">No media attached yet.</p>}
              {attachments.map((attachment) => (
                <div key={attachment.id} className="rounded-2xl border border-white/8 bg-white/[0.03] p-3">
                  <div className="flex items-center justify-between gap-3">
                    <p className="truncate text-sm font-medium text-white">{attachment.name}</p>
                    <span className="text-xs uppercase tracking-[0.22em] text-slate-500">{attachment.kind}</span>
                  </div>
                  <p className="mt-1 text-xs text-slate-400">{attachment.mime_type}</p>
                </div>
              ))}
            </div>
          </div>

          {error && <p className="rounded-2xl border border-rose-300/20 bg-rose-300/10 px-4 py-3 text-sm text-rose-100">{error}</p>}

          {mode !== "voice" && (
            <button
              type="button"
              onClick={() => submitPayload()}
              disabled={isSubmitting}
              className="flex w-full items-center justify-center gap-3 rounded-2xl border border-cyan-300/30 bg-cyan-300/10 px-5 py-4 text-sm font-medium text-cyan-100 transition hover:bg-cyan-300/15 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Send className="h-4 w-4" />
              {isSubmitting ? "Launching verification..." : "Launch Truth Verification"}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

function TogglePill({
  active,
  icon,
  label,
  sublabel,
  onClick,
}: {
  active: boolean;
  icon: React.ReactNode;
  label: string;
  sublabel: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`rounded-2xl border p-3 text-left transition ${
        active ? "border-emerald-300/30 bg-emerald-300/10 text-emerald-100" : "border-white/10 bg-white/[0.03] text-slate-300"
      }`}
    >
      <div className="flex items-center gap-2 text-sm font-medium">
        {icon}
        {label}
      </div>
      <p className="mt-1 text-xs uppercase tracking-[0.22em] opacity-70">{sublabel}</p>
    </button>
  );
}

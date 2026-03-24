"use client";

import { useMemo, useState } from "react";
import { Languages, Loader2, Volume2, VolumeX } from "lucide-react";
import { generateNarration, SUPPORTED_LANGUAGES, type FullReport } from "@/lib/api";

interface StoryPanelProps {
  jobId: string | null;
  report: FullReport | null;
}

export default function StoryPanel({ jobId, report }: StoryPanelProps) {
  const [language, setLanguage] = useState("en");
  const [story, setStory] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [playing, setPlaying] = useState(false);

  const speechCode = useMemo(
    () => SUPPORTED_LANGUAGES.find((item) => item.code === language)?.speechCode || "en-US",
    [language],
  );

  if (!report || !jobId) {
    return null;
  }
  const activeJobId = jobId;

  async function handleGenerate() {
    setLoading(true);
    setError(null);
    try {
      const nextStory = await generateNarration(activeJobId, language);
      setStory(nextStory);
    } catch (generationError) {
      setError(generationError instanceof Error ? generationError.message : "Unable to generate the story.");
    } finally {
      setLoading(false);
    }
  }

  function handlePlayback() {
    if (!story || !window.speechSynthesis) {
      return;
    }
    if (playing) {
      window.speechSynthesis.cancel();
      setPlaying(false);
      return;
    }

    const voices = window.speechSynthesis.getVoices();
    const langPrefix = speechCode.split("-")[0];
    const voice = voices.find((item) => item.lang.startsWith(langPrefix) && !item.localService) || voices.find((item) => item.lang.startsWith(langPrefix));
    const sentences = story.match(/[^.!?]+[.!?]+/g) || [story];
    const chunks: string[] = [];
    let current = "";

    for (const sentence of sentences) {
      if ((current + sentence).length > 220) {
        if (current) {
          chunks.push(current.trim());
        }
        current = sentence;
      } else {
        current += sentence;
      }
    }
    if (current) {
      chunks.push(current.trim());
    }

    setPlaying(true);

    const speakChunk = (index: number) => {
      if (index >= chunks.length) {
        setPlaying(false);
        return;
      }
      const utterance = new SpeechSynthesisUtterance(chunks[index]);
      utterance.lang = speechCode;
      utterance.rate = 0.9;
      utterance.pitch = 1.02;
      if (voice) {
        utterance.voice = voice;
      }
      utterance.onend = () => speakChunk(index + 1);
      utterance.onerror = () => setPlaying(false);
      window.speechSynthesis.speak(utterance);
    };

    speakChunk(0);
  }

  return (
    <div className="rounded-3xl border border-slate-800 bg-slate-950/80 p-5">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <div>
          <p className="text-xs uppercase tracking-[0.3em] text-slate-500">Story Console</p>
          <h3 className="mt-2 text-lg font-semibold text-white">Tell the case as a story</h3>
          <p className="mt-3 max-w-2xl text-sm leading-7 text-slate-300">
            Generate a detective-style summary in multiple languages, then play it back in the browser when you want the case narrated out loud.
          </p>
        </div>

        <div className="flex flex-col gap-3 sm:flex-row">
          <div className="rounded-2xl border border-white/10 bg-black/20 p-3">
            <div className="flex items-center gap-2 text-[11px] uppercase tracking-[0.24em] text-slate-500">
              <Languages className="h-4 w-4" />
              Story Language
            </div>
            <select
              value={language}
              onChange={(event) => setLanguage(event.target.value)}
              className="mt-2 min-w-40 rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white outline-none"
            >
              {SUPPORTED_LANGUAGES.map((item) => (
                <option key={item.code} value={item.code}>
                  {item.name}
                </option>
              ))}
            </select>
          </div>

          <button
            type="button"
            onClick={handleGenerate}
            disabled={loading}
            className="rounded-2xl border border-cyan-300/30 bg-cyan-300/10 px-5 py-4 text-sm font-medium text-cyan-100 transition hover:bg-cyan-300/15 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {loading ? (
              <span className="inline-flex items-center gap-2">
                <Loader2 className="h-4 w-4 animate-spin" />
                Generating story...
              </span>
            ) : (
              "Generate Story"
            )}
          </button>
        </div>
      </div>

      {error && <p className="mt-4 rounded-2xl border border-rose-300/20 bg-rose-300/10 px-4 py-3 text-sm text-rose-100">{error}</p>}

      {story && (
        <div className="mt-5 rounded-3xl border border-white/8 bg-black/20 p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-xs uppercase tracking-[0.24em] text-slate-500">Narrative Output</p>
            <button
              type="button"
              onClick={handlePlayback}
              className={`inline-flex items-center gap-2 rounded-2xl px-4 py-2 text-sm font-medium transition ${
                playing ? "bg-rose-500 text-white hover:bg-rose-400" : "bg-violet-500 text-white hover:bg-violet-400"
              }`}
            >
              {playing ? <VolumeX className="h-4 w-4" /> : <Volume2 className="h-4 w-4" />}
              {playing ? "Stop Story" : "Play Story"}
            </button>
          </div>
          <p className="mt-4 text-sm leading-7 text-slate-200">{story}</p>
        </div>
      )}
    </div>
  );
}

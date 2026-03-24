"use client";

import { useEffect, useState } from "react";
import { RotateCcw } from "lucide-react";
import Dashboard from "@/components/Dashboard";
import MultiInputHub from "@/components/MultiInputHub";
import { fetchRadar, startVerification, useVerificationStream, type FullReport, type InputRequest, type RadarItem, type StreamMessage } from "@/lib/api";

export default function HomePage() {
  const [jobId, setJobId] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [radar, setRadar] = useState<RadarItem[]>([]);
  const [radarLoading, setRadarLoading] = useState(true);

  const { messages, report, isComplete, error } = useVerificationStream(jobId);

  useEffect(() => {
    let active = true;

    async function loadRadar() {
      try {
        const items = await fetchRadar(6);
        if (active) {
          setRadar(items);
        }
      } catch {
        if (active) {
          setRadar([]);
        }
      } finally {
        if (active) {
          setRadarLoading(false);
        }
      }
    }

    loadRadar();
    const interval = window.setInterval(loadRadar, 60000);
    return () => {
      active = false;
      window.clearInterval(interval);
    };
  }, []);

  async function handleSubmit(payload: InputRequest) {
    setIsSubmitting(true);
    setSubmitError(null);
    try {
      const response = await startVerification(payload);
      setJobId(response.job_id);
    } catch (submissionError) {
      setSubmitError(submissionError instanceof Error ? submissionError.message : "Failed to start verification");
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <main className="min-h-screen bg-[radial-gradient(circle_at_top,rgba(56,189,248,0.12),transparent_35%),radial-gradient(circle_at_bottom_right,rgba(251,191,36,0.08),transparent_25%),#020617] px-4 py-6 text-white sm:px-6 lg:px-8">
      <div className="mx-auto max-w-7xl space-y-5">
        <MultiInputHub onSubmit={handleSubmit} isSubmitting={isSubmitting} />

        {submitError && <Banner tone="rose" text={submitError} />}
        {error && <Banner tone="rose" text={error} />}

        <Dashboard jobId={jobId} report={report} messages={messages} radar={radar} radarLoading={radarLoading} />

        {jobId && isComplete && (
          <div className="flex justify-center">
            <button
              type="button"
              onClick={() => setJobId(null)}
              className="flex items-center gap-3 rounded-full border border-slate-700 bg-slate-900/70 px-5 py-3 text-sm text-slate-200 transition hover:border-slate-500 hover:bg-slate-900"
            >
              <RotateCcw className="h-4 w-4" />
              Start another investigation
            </button>
          </div>
        )}
      </div>
    </main>
  );
}

function Banner({ tone, text }: { tone: "rose"; text: string }) {
  const classes = tone === "rose" ? "border-rose-300/20 bg-rose-300/10 text-rose-100" : "";
  return <div className={`rounded-2xl border px-4 py-3 text-sm ${classes}`}>{text}</div>;
}

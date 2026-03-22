"use client";
import React, { useEffect, useRef } from "react";
import { type StreamMessage } from "@/lib/api";

const CATEGORY_COLORS: Record<string, string> = {
  INPUT: "text-gray-300",
  EXTRACT: "text-cyan-400",
  DEPENDENCY: "text-indigo-400",
  SEARCH: "text-blue-400",
  SOURCE: "text-blue-300",
  VERIFY: "text-emerald-400",
  BAYES: "text-teal-400",
  VERDICT: "text-white font-bold",
  SURGERY: "text-rose-400",
  TEMPORAL: "text-amber-400",
  BIAS: "text-purple-400",
  "AI-DETECT": "text-orange-400",
  MEDIA: "text-pink-400",
  AUDIT: "text-yellow-400",
  REPORT: "text-green-400 font-bold",
  ERROR: "text-red-500 font-bold",
};

const CATEGORY_BADGES: Record<string, string> = {
  INPUT: "bg-gray-700",
  EXTRACT: "bg-cyan-900/50",
  DEPENDENCY: "bg-indigo-900/50",
  SEARCH: "bg-blue-900/50",
  SOURCE: "bg-blue-900/30",
  VERIFY: "bg-emerald-900/50",
  BAYES: "bg-teal-900/50",
  VERDICT: "bg-gray-600",
  SURGERY: "bg-rose-900/50",
  TEMPORAL: "bg-amber-900/50",
  BIAS: "bg-purple-900/50",
  "AI-DETECT": "bg-orange-900/50",
  MEDIA: "bg-pink-900/50",
  AUDIT: "bg-yellow-900/50",
  REPORT: "bg-green-900/50",
  ERROR: "bg-red-900/50",
};

interface LiveStreamProps {
  messages: StreamMessage[];
  isComplete: boolean;
}

export default function LiveStream({ messages, isComplete }: LiveStreamProps) {
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (containerRef.current) {
      containerRef.current.scrollTop = containerRef.current.scrollHeight;
    }
  }, [messages]);

  const totalSteps = 9;
  const currentStep = (() => {
    if (messages.length === 0) return 0;
    const cats = messages.map((m) => m.category || "");
    if (cats.includes("REPORT")) return 9;
    if (cats.includes("AUDIT")) return 8;
    if (cats.includes("MEDIA")) return 7;
    if (cats.includes("AI-DETECT")) return 6;
    if (cats.includes("BIAS")) return 5;
    if (cats.includes("VERDICT") || cats.includes("SURGERY")) return 4;
    if (cats.includes("BAYES") || cats.includes("VERIFY")) return 3;
    if (cats.includes("SEARCH") || cats.includes("SOURCE")) return 2;
    if (cats.includes("EXTRACT")) return 1;
    return 0;
  })();

  return (
    <div className="flex flex-col h-full">
      {/* Progress bar */}
      <div className="px-4 py-2 border-b border-gray-800">
        <div className="flex items-center justify-between text-xs text-gray-400 mb-1">
          <span>Pipeline Progress</span>
          <span>{isComplete ? "Complete" : `Step ${currentStep}/${totalSteps}`}</span>
        </div>
        <div className="w-full h-1.5 bg-gray-800 rounded-full overflow-hidden">
          <div
            className="h-full bg-blue-500 rounded-full transition-all duration-500"
            style={{ width: `${(currentStep / totalSteps) * 100}%` }}
          />
        </div>
      </div>

      {/* Stream */}
      <div
        ref={containerRef}
        className="terminal-stream flex-1 overflow-y-auto p-4 space-y-0.5"
        style={{ maxHeight: "500px" }}
      >
        {messages.length === 0 && (
          <div className="text-gray-500 italic">Waiting for pipeline to start...</div>
        )}
        {messages.map((msg, i) => {
          const cat = msg.category || "INPUT";
          const colorClass = CATEGORY_COLORS[cat] || "text-gray-300";
          const badgeClass = CATEGORY_BADGES[cat] || "bg-gray-700";
          const isLast = i === messages.length - 1 && !isComplete;

          return (
            <div
              key={i}
              className={`flex items-start gap-2 line-new ${isLast ? "animate-fade-in" : ""}`}
            >
              <span
                className={`inline-block px-1.5 py-0.5 rounded text-[10px] uppercase tracking-wider font-semibold shrink-0 mt-0.5 ${badgeClass} ${colorClass}`}
              >
                {cat}
              </span>
              <span className={`${colorClass} break-all`}>{msg.message}</span>
            </div>
          );
        })}
        {!isComplete && messages.length > 0 && (
          <div className="flex items-center gap-2 text-blue-400 mt-2">
            <div className="w-2 h-2 bg-blue-400 rounded-full animate-pulse" />
            <span className="text-xs">Processing...</span>
          </div>
        )}
      </div>
    </div>
  );
}
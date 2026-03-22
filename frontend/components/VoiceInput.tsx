"use client";
import React, { useState, useRef, useCallback, useEffect } from "react";
import { Mic, MicOff, Volume2, VolumeX, Globe, Languages, Send, Loader2 } from "lucide-react";
import { SUPPORTED_LANGUAGES } from "@/lib/api";

interface VoiceInputProps {
  onTranscript: (text: string, langCode: string) => void;
  onSubmit?: (text: string, langCode: string) => void;
  outputLanguage: string;
  onOutputLanguageChange: (lang: string) => void;
}

export default function VoiceInput({
  onTranscript,
  onSubmit,
  outputLanguage,
  onOutputLanguageChange,
}: VoiceInputProps) {
  const [isRecording, setIsRecording] = useState(false);
  const [isStarting, setIsStarting] = useState(false);
  const [transcript, setTranscript] = useState("");
  const [interimTranscript, setInterimTranscript] = useState("");
  const [selectedInputLang, setSelectedInputLang] = useState("en-US");
  const [detectedLang, setDetectedLang] = useState<string | null>(null);
  const [audioLevel, setAudioLevel] = useState(0);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState<string>("Tap to start recording");
  const recognitionRef = useRef<any>(null);
  const audioContextRef = useRef<AudioContext | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const animFrameRef = useRef<number>(0);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (recognitionRef.current) {
        try { recognitionRef.current.stop(); } catch {}
      }
      if (animFrameRef.current) {
        cancelAnimationFrame(animFrameRef.current);
      }
      if (audioContextRef.current) {
        audioContextRef.current.close();
      }
    };
  }, []);

  const startAudioVisualization = useCallback(async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const audioContext = new AudioContext();
      const source = audioContext.createMediaStreamSource(stream);
      const analyser = audioContext.createAnalyser();
      analyser.fftSize = 256;
      source.connect(analyser);
      audioContextRef.current = audioContext;
      analyserRef.current = analyser;

      const dataArray = new Uint8Array(analyser.frequencyBinCount);
      const updateLevel = () => {
        analyser.getByteFrequencyData(dataArray);
        const avg = dataArray.reduce((sum, val) => sum + val, 0) / dataArray.length;
        setAudioLevel(avg / 255);
        animFrameRef.current = requestAnimationFrame(updateLevel);
      };
      updateLevel();
    } catch {
      // Audio visualization not available
    }
  }, []);

  const stopAudioVisualization = useCallback(() => {
    if (animFrameRef.current) {
      cancelAnimationFrame(animFrameRef.current);
    }
    if (audioContextRef.current) {
      audioContextRef.current.close();
      audioContextRef.current = null;
    }
    setAudioLevel(0);
  }, []);

  const startRecording = useCallback(() => {
    setErrorMessage(null);
    setIsStarting(true);
    setStatusMessage("Starting microphone...");

    const SpeechRecognition =
      (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRecognition) {
      setErrorMessage("Speech recognition not supported. Use Chrome or Edge.");
      setIsStarting(false);
      setStatusMessage("Tap to start recording");
      return;
    }

    const recognition = new SpeechRecognition();
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.lang = selectedInputLang;
    recognition.maxAlternatives = 1;

    let finalText = "";

    recognition.onstart = () => {
      setIsStarting(false);
      setIsRecording(true);
      setStatusMessage("Listening... Speak now!");
      setErrorMessage(null);
    };

    recognition.onresult = (event: any) => {
      let interim = "";
      let final = "";
      for (let i = 0; i < event.results.length; i++) {
        const result = event.results[i];
        if (result.isFinal) {
          final += result[0].transcript;
        } else {
          interim += result[0].transcript;
        }
      }
      finalText = final;
      setTranscript(final);
      setInterimTranscript(interim);
      setStatusMessage("Listening...");
      onTranscript(final + interim, selectedInputLang.split("-")[0]);
    };

    recognition.onerror = (event: any) => {
      console.error("Speech recognition error:", event.error);
      setIsStarting(false);

      let userMessage = "An error occurred";
      switch (event.error) {
        case "not-allowed":
          userMessage = "Microphone access denied. Please allow microphone in browser settings.";
          break;
        case "no-speech":
          userMessage = "No speech detected. Try speaking louder.";
          setStatusMessage("No speech detected - try again");
          return; // Don't stop recording for no-speech
        case "audio-capture":
          userMessage = "No microphone found. Please connect a microphone.";
          break;
        case "network":
          userMessage = "Network error. Check your connection.";
          break;
        case "aborted":
          userMessage = "Recording was stopped.";
          break;
        default:
          userMessage = `Error: ${event.error}`;
      }

      setErrorMessage(userMessage);
      setIsRecording(false);
      setStatusMessage("Tap to start recording");
      stopAudioVisualization();
    };

    recognition.onend = () => {
      setIsRecording(false);
      setIsStarting(false);
      stopAudioVisualization();
      setInterimTranscript("");
      setStatusMessage(finalText.trim() ? "Recording complete" : "Tap to start recording");

      if (finalText.trim()) {
        const langCode = selectedInputLang.split("-")[0];
        setDetectedLang(langCode);
      }
    };

    recognitionRef.current = recognition;

    try {
      recognition.start();
      startAudioVisualization();
    } catch (err: any) {
      setErrorMessage(`Failed to start: ${err.message || "Unknown error"}`);
      setIsStarting(false);
      setStatusMessage("Tap to start recording");
    }
  }, [selectedInputLang, onTranscript, startAudioVisualization, stopAudioVisualization]);

  const stopRecording = useCallback(() => {
    if (recognitionRef.current) {
      recognitionRef.current.stop();
    }
    setIsRecording(false);
    stopAudioVisualization();
  }, [stopAudioVisualization]);

  const handleSubmit = useCallback(() => {
    const text = (transcript + " " + interimTranscript).trim();
    if (text && onSubmit) {
      onSubmit(text, selectedInputLang.split("-")[0]);
    }
  }, [transcript, interimTranscript, selectedInputLang, onSubmit]);

  const fullTranscript = (transcript + " " + interimTranscript).trim();

  return (
    <div className="space-y-4">
      {/* Language selectors */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div>
          <label className="text-xs text-gray-400 mb-1 flex items-center gap-1">
            <Mic className="w-3 h-3" /> Input Language
          </label>
          <select
            value={selectedInputLang}
            onChange={(e) => setSelectedInputLang(e.target.value)}
            className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-500"
          >
            {SUPPORTED_LANGUAGES.map((l) => (
              <option key={l.speechCode} value={l.speechCode}>
                {l.name}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="text-xs text-gray-400 mb-1 flex items-center gap-1">
            <Languages className="w-3 h-3" /> Output Language
          </label>
          <select
            value={outputLanguage}
            onChange={(e) => onOutputLanguageChange(e.target.value)}
            className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-500"
          >
            {SUPPORTED_LANGUAGES.map((l) => (
              <option key={l.code} value={l.code}>
                {l.name}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Record button with audio level indicator */}
      <div className="flex flex-col items-center gap-3 py-4">
        <div className="relative">
          {/* Audio level ring */}
          {isRecording && (
            <div
              className="absolute inset-0 rounded-full border-4 border-red-500 transition-transform"
              style={{
                transform: `scale(${1 + audioLevel * 0.5})`,
                opacity: 0.3 + audioLevel * 0.7,
              }}
            />
          )}
          <button
            onClick={isRecording ? stopRecording : startRecording}
            disabled={isStarting}
            className={`relative w-20 h-20 rounded-full flex items-center justify-center transition-all z-10 ${
              isStarting
                ? "bg-yellow-500 cursor-wait"
                : isRecording
                ? "bg-red-500 shadow-lg shadow-red-500/40 animate-pulse"
                : "bg-blue-600 hover:bg-blue-500 hover:shadow-lg hover:shadow-blue-500/30"
            }`}
          >
            {isStarting ? (
              <Loader2 className="w-8 h-8 text-white animate-spin" />
            ) : isRecording ? (
              <MicOff className="w-8 h-8 text-white" />
            ) : (
              <Mic className="w-8 h-8 text-white" />
            )}
          </button>
        </div>

        <div className="text-center">
          <span className={`text-sm ${isRecording ? "text-red-400 font-medium" : "text-gray-400"}`}>
            {isRecording ? (
              <span className="flex items-center justify-center gap-2">
                <span className="w-3 h-3 bg-red-500 rounded-full animate-ping" />
                {statusMessage}
              </span>
            ) : isStarting ? (
              <span className="flex items-center justify-center gap-2 text-yellow-400">
                <Loader2 className="w-4 h-4 animate-spin" />
                {statusMessage}
              </span>
            ) : (
              statusMessage
            )}
          </span>

          {/* Error message */}
          {errorMessage && (
            <div className="mt-2 px-3 py-2 bg-red-500/20 border border-red-500/30 rounded-lg">
              <p className="text-xs text-red-400">{errorMessage}</p>
            </div>
          )}

          {detectedLang && !isRecording && !errorMessage && (
            <div className="mt-1">
              <span className="text-xs px-2 py-0.5 bg-blue-500/20 text-blue-300 rounded-full">
                Detected: {SUPPORTED_LANGUAGES.find((l) => l.code === detectedLang)?.name || detectedLang}
              </span>
            </div>
          )}
        </div>
      </div>

      {/* Transcript display */}
      {fullTranscript && (
        <div className="bg-gray-800/50 border border-gray-700 rounded-lg p-4 space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs text-gray-400 uppercase tracking-wide">Transcript</span>
            <div className="flex items-center gap-2">
              <PlaybackButton text={fullTranscript} lang={selectedInputLang} />
            </div>
          </div>
          <p className="text-sm text-gray-200 leading-relaxed">
            {transcript}
            {interimTranscript && (
              <span className="text-gray-500 italic"> {interimTranscript}</span>
            )}
          </p>

          {/* Submit button */}
          {onSubmit && !isRecording && fullTranscript.length > 5 && (
            <button
              onClick={handleSubmit}
              className="w-full mt-2 flex items-center justify-center gap-2 px-4 py-2.5 bg-blue-600 hover:bg-blue-500 rounded-lg text-sm font-medium transition"
            >
              <Send className="w-4 h-4" /> Verify This Claim
            </button>
          )}
        </div>
      )}
    </div>
  );
}


// ═══════════════════════════════════════════════════════════════════════════════
// Playback Button — TTS with language-specific voice selection
// ═══════════════════════════════════════════════════════════════════════════════

function PlaybackButton({ text, lang }: { text: string; lang: string }) {
  const [playing, setPlaying] = useState(false);

  const handleSpeak = () => {
    if (!window.speechSynthesis) return;
    if (playing) {
      window.speechSynthesis.cancel();
      setPlaying(false);
      return;
    }
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = lang;
    utterance.rate = 0.9;
    utterance.pitch = 1.0;

    // Try to find a voice matching the language
    const voices = window.speechSynthesis.getVoices();
    const langPrefix = lang.split("-")[0];
    const matchingVoice = voices.find(
      (v) => v.lang.startsWith(langPrefix) && !v.localService
    ) || voices.find(
      (v) => v.lang.startsWith(langPrefix)
    );
    if (matchingVoice) {
      utterance.voice = matchingVoice;
    }

    utterance.onend = () => setPlaying(false);
    utterance.onerror = () => setPlaying(false);
    setPlaying(true);
    window.speechSynthesis.speak(utterance);
  };

  return (
    <button
      onClick={handleSpeak}
      className="text-xs text-blue-400 hover:text-blue-300 flex items-center gap-1"
    >
      {playing ? <VolumeX className="w-3 h-3" /> : <Volume2 className="w-3 h-3" />}
      {playing ? "Stop" : "Play"}
    </button>
  );
}


// ═══════════════════════════════════════════════════════════════════════════════
// Narrate Button — "Tell Me The Story" with language-aware TTS
// ═══════════════════════════════════════════════════════════════════════════════

export function NarrateButton({
  text,
  lang = "en",
}: {
  text: string;
  lang?: string;
}) {
  const [playing, setPlaying] = useState(false);

  const handleSpeak = () => {
    if (!window.speechSynthesis) return;
    if (playing) {
      window.speechSynthesis.cancel();
      setPlaying(false);
      return;
    }

    // Split into chunks for long narrations (some browsers limit utterance length)
    const sentences = text.match(/[^.!?]+[.!?]+/g) || [text];
    const chunks: string[] = [];
    let current = "";

    for (const sentence of sentences) {
      if ((current + sentence).length > 200) {
        if (current) chunks.push(current.trim());
        current = sentence;
      } else {
        current += sentence;
      }
    }
    if (current) chunks.push(current.trim());

    // Find best voice for language
    const voices = window.speechSynthesis.getVoices();
    const langPrefix = lang.split("-")[0];
    const voice = voices.find(
      (v) => v.lang.startsWith(langPrefix) && !v.localService
    ) || voices.find(
      (v) => v.lang.startsWith(langPrefix)
    );

    setPlaying(true);

    const speakChunk = (index: number) => {
      if (index >= chunks.length) {
        setPlaying(false);
        return;
      }
      const utterance = new SpeechSynthesisUtterance(chunks[index]);
      utterance.lang = lang;
      utterance.rate = 0.85;
      utterance.pitch = 1.05;
      if (voice) utterance.voice = voice;
      utterance.onend = () => speakChunk(index + 1);
      utterance.onerror = () => setPlaying(false);
      window.speechSynthesis.speak(utterance);
    };

    speakChunk(0);
  };

  return (
    <button
      onClick={handleSpeak}
      className={`flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition ${
        playing
          ? "bg-red-600 hover:bg-red-500"
          : "bg-purple-600 hover:bg-purple-500"
      }`}
    >
      {playing ? <VolumeX className="w-4 h-4" /> : <Volume2 className="w-4 h-4" />}
      {playing ? "Stop Narration" : "🎙️ Tell Me The Story"}
    </button>
  );
}
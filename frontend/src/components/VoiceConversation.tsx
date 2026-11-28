import { lazy, Suspense, useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { api, errorText } from "../api";
import type { ExchangeView } from "../types";
import type { PatientAvatarHandle } from "./PatientAvatar";
const PatientAvatar = lazy(() => import("./PatientAvatar"));

type Phase = "idle" | "connecting" | "ready" | "recording" | "transcribing" | "thinking" | "preparing" | "speaking";

interface Props {
  patientName: string;
  patientAge: number;
  caseId: string;
  personaId: string;
  trust: number;
  rapport: number;
  replaying: boolean;
  replayAudio: HTMLAudioElement | null;
  pending: ExchangeView | null;
  onSend: (text: string) => Promise<ExchangeView | null>;
  onComplete: (id: string) => Promise<boolean>;
  onActiveChange: (active: boolean) => void;
}

const phaseLabel: Record<Phase, string> = {
  idle: "Ready when you are", connecting: "Connecting microphone", ready: "Your turn to speak", recording: "Listening to you",
  transcribing: "Understanding your question", thinking: "The patient is thinking",
  preparing: "Preparing the response", speaking: "Patient is speaking",
};

export default function VoiceConversation({ patientName, patientAge, caseId, personaId, trust, rapport, replaying, replayAudio, pending, onSend, onComplete, onActiveChange }: Props) {
  const [phase, setPhase] = useState<Phase>("idle");
  const phaseRef = useRef<Phase>("idle");
  const [error, setError] = useState("");
  const [playingAudio, setPlayingAudio] = useState<HTMLAudioElement | null>(null);
  const [available, setAvailable] = useState<boolean | null>(null);
  const avatar = useRef<PatientAvatarHandle>(null);
  const stream = useRef<MediaStream | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const audio = useRef<HTMLAudioElement | null>(null);
  const audioUrl = useRef<string | null>(null);
  const cancelAudio = useRef<(() => void) | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const active = useRef(false);
  const mounted = useRef(false);
  const recordingStarted = useRef(0);
  const turnId = useRef(0);
  const callbacks = useRef({ onSend, onComplete, onActiveChange });
  callbacks.current = { onSend, onComplete, onActiveChange };

  const setPhaseSafe = (next: Phase) => { phaseRef.current = next; if (mounted.current) setPhase(next); };

  useEffect(() => {
    mounted.current = true;
    api.voiceStatus().then((value) => { if (mounted.current) setAvailable(value.available); })
      .catch(() => { if (mounted.current) setAvailable(false); });
    return () => {
      mounted.current = false;
      active.current = false;
      turnId.current += 1;
      if (timer.current) clearTimeout(timer.current);
      if (recorder.current?.state === "recording") recorder.current.stop();
      cancelAudio.current?.();
      stream.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  const stop = () => {
    active.current = false;
    turnId.current += 1;
    if (timer.current) clearTimeout(timer.current);
    if (recorder.current?.state === "recording") recorder.current.stop();
    cancelAudio.current?.();
    stream.current?.getTracks().forEach((track) => track.stop());
    stream.current = null;
    callbacks.current.onActiveChange(false);
    setPhaseSafe("idle");
  };

  const playResponse = async (exchange: ExchangeView, run: number) => {
    setPhaseSafe("preparing");
    const blob = await api.speech(exchange.id);
    if (!active.current || run !== turnId.current) return;
    const url = URL.createObjectURL(blob);
    audioUrl.current = url;
    const player = new Audio(url);
    audio.current = player;
    try {
      await new Promise<void>((resolve, reject) => {
        player.onended = () => resolve();
        player.onerror = () => reject(new Error("The patient audio could not be played."));
        cancelAudio.current = () => { player.pause(); reject(new Error("Playback stopped.")); };
        setPhaseSafe("speaking");
        void player.play().then(() => { if (mounted.current) setPlayingAudio(player); }).catch(() => reject(new Error("Playback was blocked. Press Listen again to retry.")));
      });
      if (!active.current || run !== turnId.current) return;
      const completed = await callbacks.current.onComplete(exchange.id);
      if (!completed) throw new Error("Could not confirm playback. Please try again.");
      if (active.current && run === turnId.current) setPhaseSafe("ready");
    } finally {
      cancelAudio.current = null;
      if (mounted.current) setPlayingAudio(null);
      audio.current = null;
      if (audioUrl.current) URL.revokeObjectURL(audioUrl.current);
      audioUrl.current = null;
    }
  };

  const handleFailure = (err: unknown, run: number) => {
    if (!mounted.current || run !== turnId.current) return;
    setError(errorText(err));
    setPhaseSafe("ready");
  };

  const start = async () => {
    if (phaseRef.current !== "idle") return;
    // Resume Web Audio directly in the user's click handler, before any awaits.
    void avatar.current?.activateAudio().catch(() => {});
    setError("");
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError("Your browser does not support microphone recording."); return;
    }
    const run = ++turnId.current;
    setPhaseSafe("connecting");
    callbacks.current.onActiveChange(true);
    try {
      const media = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!mounted.current || run !== turnId.current) { media.getTracks().forEach((track) => track.stop()); return; }
      stream.current = media;
      active.current = true;
      setPhaseSafe("ready");
    } catch (err) {
      if (mounted.current && run === turnId.current) {
        setError(errorText(err));
        callbacks.current.onActiveChange(false);
        setPhaseSafe("idle");
      }
    }
  };

  const beginRecording = () => {
    if (!active.current || phaseRef.current !== "ready" || pending || !stream.current || recorder.current?.state === "recording") return;
    setError("");
    try {
      const mime = ["audio/webm", "audio/mp4", "audio/ogg"].find((type) => MediaRecorder.isTypeSupported(type));
      const recording = mime ? new MediaRecorder(stream.current, { mimeType: mime }) : new MediaRecorder(stream.current);
      recorder.current = recording;
      const chunks: BlobPart[] = [];
      const run = ++turnId.current;
      recordingStarted.current = Date.now();
      recording.ondataavailable = (event) => { if (event.data.size) chunks.push(event.data); };
      recording.onstop = () => {
        if (timer.current) clearTimeout(timer.current);
        recorder.current = null;
        if (!active.current || run !== turnId.current) return;
        if (Date.now() - recordingStarted.current < 250 || !chunks.length) {
          setError("Hold the button while you speak, then release it."); setPhaseSafe("ready"); return;
        }
        void (async () => {
          setPhaseSafe("transcribing");
          const result = await api.transcribe(new Blob(chunks, { type: recording.mimeType || "audio/webm" }));
          if (!active.current || run !== turnId.current) return;
          const text = result.text.trim();
          if (!text || text.length > 1000) throw new Error("The transcript is empty or too long. Please try a shorter question.");
          setPhaseSafe("thinking");
          const exchange = await callbacks.current.onSend(text);
          if (!exchange) throw new Error("The question could not be sent. Please try again.");
          if (!active.current || run !== turnId.current) return;
          await playResponse(exchange, run);
        })().catch((err) => handleFailure(err, run));
      };
      recording.start();
      setPhaseSafe("recording");
      timer.current = setTimeout(() => { if (recording.state === "recording") recording.stop(); }, 60000);
    } catch (err) { setError(errorText(err)); setPhaseSafe("ready"); }
  };

  const endRecording = () => {
    if (recorder.current?.state === "recording") recorder.current.stop();
  };
  const pointerDown = (event: PointerEvent<HTMLButtonElement>) => {
    if (event.button !== 0) return;
    event.preventDefault(); event.currentTarget.setPointerCapture(event.pointerId); beginRecording();
  };
  const keyDown = (event: KeyboardEvent<HTMLButtonElement>) => {
    if ((event.key === " " || event.key === "Enter") && !event.repeat) { event.preventDefault(); beginRecording(); }
  };
  const keyUp = (event: KeyboardEvent<HTMLButtonElement>) => {
    if (event.key === " " || event.key === "Enter") { event.preventDefault(); endRecording(); }
  };

  const replay = () => {
    if (!pending || !active.current || phaseRef.current !== "ready") return;
    void avatar.current?.activateAudio().catch(() => {});
    setError("");
    const run = ++turnId.current;
    void playResponse(pending, run).catch((err) => handleFailure(err, run));
  };

  const displayPhase = replaying && phase === "idle" ? "speaking" : phase;
  return <section className={`voice-stage phase-${displayPhase}`} aria-label="Voice conversation">
    <div className="voice-stage-inner">
      <div className="voice-eyebrow"><span className="voice-dot" /> VIRTUAL CONSULTATION <span className="voice-eyebrow-divider">/</span> PATIENT ROOM</div>
      <Suspense fallback={<div className="patient-portrait"><div className="patient-loading">Preparing your patient…</div></div>}>
        <PatientAvatar ref={avatar} caseId={caseId} personaId={personaId} trust={trust} rapport={rapport}
          audio={playingAudio ?? replayAudio} listening={phase === "recording"} />
      </Suspense>
      <div className="patient-nameplate"><h2>{patientName}</h2><span className="patient-age">{patientAge} years old</span></div>
      <div className="voice-status" role="status" aria-live="polite"><span className="voice-status-dot" />{phaseLabel[displayPhase]}</div>
      <p className="voice-instructions">
        {replaying && phase === "idle" ? "Listening to a previous response." : pending ? "The last response has not been fully played. Listen again or read it under Conversation." :
          phase === "idle" ? "Start the conversation, then hold the microphone while you speak." :
          phase === "ready" ? "Hold the microphone to speak. Release it to hear your patient." :
          phase === "recording" ? "Release the button when you finish speaking." : "One moment, please."}
      </p>
      {error && <p className="voice-error" role="alert">{error}</p>}
      {available === false && <p className="voice-error">Voice requires OPENAI_API_KEY on the server.</p>}
      <div className="voice-actions">
        {phase === "idle" ? <button className="voice-start" disabled={available !== true || replaying} onClick={() => void start()}>Start voice conversation <span aria-hidden="true">↗</span></button> : <>
          {pending && phase === "ready" ? <button className="voice-start" onClick={replay}>Listen again</button> :
            <button className="voice-talk" aria-label="Hold to talk" disabled={phase !== "ready" && phase !== "recording"}
              onPointerDown={pointerDown} onPointerUp={endRecording} onPointerCancel={endRecording}
              onKeyDown={keyDown} onKeyUp={keyUp} onBlur={endRecording}>
              <svg width="27" height="27" viewBox="0 0 24 24" fill="none" aria-hidden="true"><rect x="9" y="2" width="6" height="13" rx="3" stroke="currentColor" strokeWidth="1.8"/><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v4m-3 0h6" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"/></svg>
            </button>}
          <button className="voice-stop" onClick={stop}>End voice</button>
        </>}
      </div>
      {phase !== "idle" && !pending && <span className="voice-hold-label">{phase === "recording" ? "RELEASE TO SEND" : "HOLD TO TALK"}</span>}
      <p className="voice-disclosure">Patient voice is AI-generated · Audio is not saved</p>
    </div>
  </section>;
}

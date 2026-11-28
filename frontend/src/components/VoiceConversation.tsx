import { lazy, Suspense, useEffect, useId, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from "react";
import { api, errorText } from "../api";
import type { PatientActivity } from "../avatar/activity";
import type { ExchangeView } from "../types";
import type { PatientAvatarHandle } from "./PatientAvatar";
import type { AvatarModel } from "../avatar/models";
import PatientCaption from "./PatientCaption";
const PatientAvatar = lazy(() => import("./PatientAvatar"));

type Phase = "idle" | "connecting" | "ready" | "recording" | "transcribing" | "thinking" | "preparing" | "speaking";
type SpokenReply = { exchange: ExchangeView; audio: HTMLAudioElement };

interface Props {
  patientName: string;
  avatar: AvatarModel;
  immersive: boolean;
  replay: SpokenReply | null;
  pending: ExchangeView | null;
  /** Most recent reply that was already played or shown as text. */
  revealedReply: ExchangeView | null;
  /** A typed question that is being answered right now. */
  textPending: string | null;
  /** Text input rendered inside the dock next to the microphone. */
  composer: ReactNode;
  /** The patient walked out on this branch: voice ends and `endScreen` covers the room. */
  ended: boolean;
  endScreen: ReactNode;
  /** The student finished this attempt: no more questions (retry by forking). */
  finished: boolean;
  /** Covers the room regardless of state (e.g. the feedback summary after finishing). */
  overlay?: ReactNode;
  onDiagnose?: () => void;
  onSend: (text: string, warmupId?: string | null) => Promise<ExchangeView | null>;
  onComplete: (id: string) => Promise<boolean>;
  onActiveChange: (active: boolean) => void;
}

/** Time to read the parting line before the patient walks out. */
const DEPART_DELAY_MS = 3500;
const SPOKEN_DEPART_DELAY_MS = 750;

const phaseLabel: Record<Phase, string> = {
  idle: "Ready when you are", connecting: "Connecting microphone", ready: "Your turn to speak", recording: "Listening to you",
  transcribing: "Understanding your question", thinking: "The patient is thinking",
  preparing: "Preparing the response", speaking: "Patient is speaking",
};
const patientActivity: Record<Phase, PatientActivity | null> = {
  idle: "idle", connecting: "idle", ready: "idle",
  recording: "listening", transcribing: "thinking",
  thinking: "thinking", preparing: "preparing", speaking: null,
};

export default function VoiceConversation({ patientName, avatar: avatarModel, immersive, replay: transcriptReplay, pending, revealedReply, textPending, composer, ended, endScreen, finished, overlay, onDiagnose, onSend, onComplete, onActiveChange }: Props) {
  const [phase, setPhase] = useState<Phase>("idle");
  const phaseRef = useRef<Phase>("idle");
  const [error, setError] = useState("");
  const [failedPlaybackId, setFailedPlaybackId] = useState<string | null>(null);
  const [readingReply, setReadingReply] = useState(false);
  const hintId = useId();
  const [spokenReply, setSpokenReply] = useState<SpokenReply | null>(null);
  const [voicePlayer, setVoicePlayer] = useState<HTMLAudioElement | null>(null);
  const [available, setAvailable] = useState<boolean | null>(null);
  const avatar = useRef<PatientAvatarHandle>(null);
  const stream = useRef<MediaStream | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const cancelAudio = useRef<(() => void) | null>(null);
  const initialReplyId = useRef(revealedReply?.id);
  const heardPartingReply = useRef<string | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const active = useRef(false);
  const mounted = useRef(false);
  const recordingStarted = useRef(0);
  const recordingStopped = useRef<number | null>(null);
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
    setFailedPlaybackId(null);
    setPhaseSafe("idle");
  };

  const playResponse = async (
    exchange: ExchangeView, run: number, warmupId?: string | null,
    timing?: { stoppedAt: number; transcribeAt: number; replyAt: number },
  ) => {
    setPhaseSafe("preparing");
    const speechAt = performance.now();
    const blob = await api.speech(exchange.id, warmupId);
    const audioReadyAt = performance.now();
    if (!active.current || run !== turnId.current) return;
    const url = URL.createObjectURL(blob);
    const player = new Audio(url);
    // Attach the speech analyser while the media element is still loading.
    setVoicePlayer(player);
    let cancel: (() => void) | null = null;
    try {
      await new Promise<void>((resolve, reject) => {
        player.onplaying = () => {
          if (!active.current || run !== turnId.current) return;
          if (timing) {
            const playingAt = performance.now();
            void api.logVoiceLatency(exchange.id, {
              total_ms: Math.round(playingAt - timing.stoppedAt),
              recording_finalize_ms: Math.round(timing.transcribeAt - timing.stoppedAt),
              transcription_ms: Math.round(timing.replyAt - timing.transcribeAt),
              reply_ms: Math.round(speechAt - timing.replyAt),
              speech_request_ms: Math.round(audioReadyAt - speechAt),
              playback_start_ms: Math.round(playingAt - audioReadyAt),
            }).catch(() => {});
          }
          setSpokenReply({ exchange, audio: player });
          setPhaseSafe("speaking");
          player.onplaying = null;
        };
        player.onended = () => {
          if (exchange.walked_out) heardPartingReply.current = exchange.id;
          resolve();
        };
        player.onerror = () => reject(new Error("The patient audio could not be played."));
        cancel = () => { player.pause(); reject(new Error("Playback stopped.")); };
        cancelAudio.current = cancel;
        void player.play().catch(reject);
      });
      if (!active.current || run !== turnId.current) return;
      const completed = await callbacks.current.onComplete(exchange.id);
      if (!completed) throw new Error("Could not confirm playback. Please try again.");
      if (active.current && run === turnId.current) {
        setFailedPlaybackId(null);
        setPhaseSafe("ready");
      }
    } finally {
      player.onplaying = player.onended = player.onerror = null;
      player.pause();
      URL.revokeObjectURL(url);
      if (cancelAudio.current === cancel) {
        cancelAudio.current = null;
        if (mounted.current) { setSpokenReply(null); setVoicePlayer(null); }
      }
    }
  };

  const handleFailure = (err: unknown, run: number) => {
    if (!mounted.current || run !== turnId.current) return;
    setError(errorText(err));
    setPhaseSafe("ready");
  };

  const handlePlaybackFailure = (exchangeId: string, run: number) => {
    if (!mounted.current || run !== turnId.current) return;
    setFailedPlaybackId(exchangeId);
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
      let warmupId: string | null = null;
      void api.prewarmVoice().then((result) => { warmupId = result.warmup_id; }).catch(() => {});
      recordingStarted.current = Date.now();
      recordingStopped.current = null;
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
          const transcribeAt = performance.now();
          const stoppedAt = recordingStopped.current ?? transcribeAt;
          const result = await api.transcribe(new Blob(chunks, { type: recording.mimeType || "audio/webm" }));
          const replyAt = performance.now();
          if (!active.current || run !== turnId.current) return;
          const text = result.text.trim();
          if (!text || text.length > 1000) throw new Error("The transcript is empty or too long. Please try a shorter question.");
          setPhaseSafe("thinking");
          const exchange = await callbacks.current.onSend(text, warmupId);
          if (!exchange) throw new Error("The question could not be sent. Please try again.");
          if (!active.current || run !== turnId.current) return;
          await playResponse(exchange, run, warmupId, { stoppedAt, transcribeAt, replyAt })
            .catch(() => handlePlaybackFailure(exchange.id, run));
        })().catch((err) => handleFailure(err, run));
      };
      recording.start();
      setPhaseSafe("recording");
      timer.current = setTimeout(endRecording, 60000);
    } catch (err) { setError(errorText(err)); setPhaseSafe("ready"); }
  };

  const endRecording = () => {
    if (recorder.current?.state === "recording") {
      recordingStopped.current = performance.now();
      recorder.current.stop();
    }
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

  // The patient stands up and leaves once the last line has been heard (or read).
  const replaying = transcriptReplay !== null;
  const busySpeaking = phase === "speaking" || phase === "preparing" || phase === "thinking" || replaying;
  const [departed, setDeparted] = useState(ended && !pending);
  useEffect(() => {
    if (!ended) { setDeparted(false); return; }
    if (busySpeaking || pending) return;
    const delay = revealedReply?.id === heardPartingReply.current ? SPOKEN_DEPART_DELAY_MS : DEPART_DELAY_MS;
    const leave = setTimeout(() => setDeparted(true), delay);
    return () => clearTimeout(leave);
  }, [ended, busySpeaking, pending, revealedReply?.id]);

  // After the walk-out line has been heard there is nobody left to talk to.
  useEffect(() => {
    if ((finished || (ended && !pending)) && phase === "ready") stop();
  }, [ended, finished, pending, phase]); // eslint-disable-line react-hooks/exhaustive-deps

  const replay = () => {
    if (!pending || !active.current || phaseRef.current !== "ready") return;
    void avatar.current?.activateAudio().catch(() => {});
    setError("");
    const run = ++turnId.current;
    void playResponse(pending, run).catch(() => handlePlaybackFailure(pending.id, run));
  };

  const displayPhase: Phase = replaying && phase === "idle" ? "speaking" : textPending && phase === "idle" ? "thinking" : phase;
  const audibleReply = spokenReply ?? transcriptReplay;
  const shownReply = audibleReply?.exchange ?? revealedReply;
  const reactionKey = audibleReply?.exchange.id ?? (revealedReply?.id !== initialReplyId.current ? revealedReply?.id : null) ?? null;
  const studentLine = textPending ?? (phase === "preparing" ? pending?.student_text : null);
  const patientLine = audibleReply?.exchange.patient_text ?? (!textPending && !pending ? revealedReply?.patient_text : null);
  const captionAudio = audibleReply?.audio ?? null;
  const leaving = departed;
  const canReplay = pending !== null && phase === "ready";
  const playbackFailed = canReplay && pending.id === failedPlaybackId;
  const retryingPlayback = phase === "preparing" && pending !== null && pending.id === failedPlaybackId;
  const hasPlaybackError = Boolean(error || playbackFailed);
  const hint = playbackFailed ? `Something went wrong. A connection or voice service issue may have interrupted playback. ${immersive ? "Try again or read the reply." : "Try again, or read the reply in the transcript."}` :
    error || (finished && !ended ? "Consultation finished. Retry from any turn in the transcript." :
    ended && !pending ? `${patientName} has left the consultation.` : available === false ? "Voice is unavailable. You can still type a question." :
    replaying && phase === "idle" ? "Replaying an earlier answer." :
    pending && phase === "idle" ? "Start voice to listen again, or read the reply in the transcript." :
    canReplay ? "The last answer was not fully played. Listen again, or read it in the transcript." :
    phase === "idle" ? "Enter to send · Shift+Enter for a new line" :
    phase === "ready" ? "Hold the microphone (or Space) while you speak; release to send." :
    phase === "recording" ? "Release to send your question." : phaseLabel[displayPhase] + "…");
  const readableReply = immersive && (phase === "idle" || canReplay) ? pending : null;

  return <section className={`consult-stage phase-${displayPhase}`} aria-label="Consultation room">
    <div className="stage-viewport">
      <div className="scene">
        <img className="scene-room" src="/assets/consultation-room.webp" alt="" decoding="async" fetchPriority="high" />
        <Suspense fallback={<div className="avatar-layer"><div className="avatar-loading">Preparing your patient…</div></div>}>
          <PatientAvatar ref={avatar} model={avatarModel} emotion={shownReply?.emotion ?? null}
            reactionKey={reactionKey} leaving={leaving}
            audio={captionAudio} speechSource={voicePlayer ?? captionAudio}
            activity={finished || overlay ? null : patientActivity[displayPhase]} />
        </Suspense>
        {/* The desk from the photo, drawn over the patient so the body disappears behind it. */}
        <img className="scene-desk" src="/assets/consultation-room.webp" alt="" aria-hidden="true" decoding="async" />
        <div className={immersive || displayPhase === "idle" ? "visually-hidden" : "scene-status"} role="status">
          <span className="voice-status-dot" aria-hidden="true" />
          <span className="visually-hidden">{patientName}: </span>{phaseLabel[displayPhase]}
        </div>
        {(studentLine || patientLine) && !leaving && (
          <div className="scene-captions">
            {studentLine && <p className="caption-student"><span>You</span>{studentLine}</p>}
            {patientLine && <PatientCaption key={shownReply?.id} text={patientLine} audio={captionAudio} />}
          </div>
        )}
        {overlay ?? (leaving && endScreen)}
      </div>
    </div>

    <div className="dock">
      <div className="dock-voice">
        {phase === "idle" ? (!immersive || available !== false) && (
          <button type="button" className="dock-start" disabled={readingReply || available !== true || replaying || (ended && !pending) || finished || Boolean(textPending)}
            title={available === false ? "Voice is unavailable on this server" : undefined} onClick={() => void start()}>
            <MicIcon /> Start voice
          </button>
        ) : canReplay || retryingPlayback ? (
          <button type="button" className="dock-start" disabled={readingReply || retryingPlayback} aria-describedby={playbackFailed ? hintId : undefined} onClick={replay}>
            {retryingPlayback ? "Trying again…" : playbackFailed ? "Try again" : "Listen again"}
          </button>
        ) : (
          <button type="button" className="dock-talk" aria-label={phase === "recording" ? "Release to send" : "Hold to talk"}
            disabled={phase !== "ready" && phase !== "recording"}
            onPointerDown={pointerDown} onPointerUp={endRecording} onPointerCancel={endRecording}
            onKeyDown={keyDown} onKeyUp={keyUp} onBlur={endRecording}>
            <MicIcon />
          </button>
        )}
        {readableReply && (
          <button type="button" className="dock-start" disabled={readingReply} onClick={async () => {
            setReadingReply(true);
            setError("");
            try {
              if (await onComplete(readableReply.id)) setFailedPlaybackId(null);
            } finally {
              setReadingReply(false);
            }
          }}>Read reply</button>
        )}
        {phase !== "idle" && <button type="button" className="dock-stop" onClick={stop}>End voice</button>}
        {onDiagnose && <button type="button" className="dock-start"
          disabled={Boolean(overlay || textPending || replaying) || (phase !== "idle" && phase !== "ready")}
          onClick={() => { if (active.current) stop(); onDiagnose(); }}>Give diagnosis</button>}
      </div>
      <div className="dock-text">{composer}</div>
      {(!immersive || hasPlaybackError) && <div className="dock-meta">
        <p id={hintId} className={hasPlaybackError ? "dock-error" : undefined} role={hasPlaybackError ? "alert" : undefined}>
          {hint}
        </p>
        {!immersive && available && <p>AI-generated voice. Audio is not saved.</p>}
      </div>}
    </div>
  </section>;
}

function MicIcon() {
  return <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden="true">
    <rect x="9" y="2" width="6" height="13" rx="3" stroke="currentColor" strokeWidth="1.8" />
    <path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v4m-3 0h6" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
  </svg>;
}

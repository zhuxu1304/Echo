import { useEffect, useRef, useState } from "react";
import { api, errorText } from "../api";

interface Props { disabled: boolean; onTranscript: (text: string) => void; onBusyChange: (busy: boolean) => void }

export default function VoiceRecorder({ disabled, onTranscript, onBusyChange }: Props) {
  const [recording, setRecording] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const recorder = useRef<MediaRecorder | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const mounted = useRef(true);

  useEffect(() => { onBusyChange(recording || busy); }, [recording, busy, onBusyChange]);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      if (timer.current) clearTimeout(timer.current);
      if (recorder.current?.state === "recording") recorder.current.stop();
      stream.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  const start = async () => {
    setError("");
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError("Recording is not supported in this browser.");
      return;
    }
    setBusy(true);
    try {
      const media = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!mounted.current) { media.getTracks().forEach((track) => track.stop()); return; }
      stream.current = media;
      const mimeType = ["audio/webm", "audio/mp4", "audio/ogg"].find((type) => MediaRecorder.isTypeSupported(type));
      const instance = mimeType ? new MediaRecorder(media, { mimeType }) : new MediaRecorder(media);
      recorder.current = instance;
      const chunks: BlobPart[] = [];
      instance.ondataavailable = (event) => { if (event.data.size) chunks.push(event.data); };
      instance.onstop = async () => {
        media.getTracks().forEach((track) => track.stop());
        stream.current = null;
        if (timer.current) clearTimeout(timer.current);
        if (!mounted.current) return;
        setRecording(false);
        setBusy(true);
        try {
          const audio = new Blob(chunks, { type: instance.mimeType || "audio/webm" });
          const result = await api.transcribe(audio);
          if (mounted.current) onTranscript(result.text);
        } catch (err) { if (mounted.current) setError(errorText(err)); }
        finally { if (mounted.current) setBusy(false); }
      };
      instance.start();
      setRecording(true);
      timer.current = setTimeout(() => { if (instance.state === "recording") instance.stop(); }, 60000);
    } catch (err) {
      stream.current?.getTracks().forEach((track) => track.stop());
      setError(errorText(err));
    } finally { if (mounted.current) setBusy(false); }
  };

  return <div className="voice-recorder">
    <button type="button" disabled={busy || (disabled && !recording)} onClick={() => recording ? recorder.current?.stop() : void start()}>
      {busy ? "Transcribing…" : recording ? "Stop recording" : "Record question"}
    </button>
    {error && <span className="warn-text" role="alert">{error}</span>}
  </div>;
}

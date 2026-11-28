import { useEffect, useRef, useState } from "react";
import { api, errorText } from "../api";

export default function VoicePlayback({ exchangeId, disabled, onPlayback }: { exchangeId: string; disabled: boolean; onPlayback: (id: string, playing: boolean, element?: HTMLAudioElement) => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [url, setUrl] = useState("");
  const active = useRef(true);
  const onPlaybackRef = useRef(onPlayback);
  onPlaybackRef.current = onPlayback;

  useEffect(() => { active.current = true; return () => { active.current = false; onPlaybackRef.current(exchangeId, false); }; }, [exchangeId]);
  useEffect(() => () => { if (url) URL.revokeObjectURL(url); }, [url]);

  const generate = async () => {
    setBusy(true); setError("");
    try {
      const audio = await api.speech(exchangeId);
      if (active.current) setUrl(URL.createObjectURL(audio));
    } catch (err) { if (active.current) setError(errorText(err)); }
    finally { if (active.current) setBusy(false); }
  };
  return <div className="voice-playback" onClick={(event) => event.stopPropagation()}>
    {!url && <button type="button" className="link" disabled={busy || disabled} onClick={() => void generate()}>{busy ? "Preparing voice…" : "Listen to patient"}</button>}
    {url && <audio controls src={url} aria-label="AI-generated patient voice"
      onPlay={(event) => { if (disabled) event.currentTarget.pause(); }}
      onPlaying={(event) => { if (disabled) event.currentTarget.pause(); else onPlayback(exchangeId, true, event.currentTarget); }}
      onPause={(event) => onPlayback(exchangeId, false, event.currentTarget)}
      onEnded={(event) => onPlayback(exchangeId, false, event.currentTarget)} />}
    {error && <span className="warn-text" role="alert">{error}</span>}
  </div>;
}

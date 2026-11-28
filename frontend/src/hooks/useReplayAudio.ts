import { useCallback, useRef, useState } from "react";

export interface ReplayAudio {
  /** Exchange whose recorded patient audio is currently replaying from the transcript. */
  exchangeId: string | null;
  audio: HTMLAudioElement | null;
  onPlayback: (id: string, playing: boolean, element?: HTMLAudioElement) => void;
}

/** Tracks transcript replays so only one plays at a time and the avatar can lip-sync to it. */
export function useReplayAudio(): ReplayAudio {
  const [exchangeId, setExchangeId] = useState<string | null>(null);
  const [audio, setAudio] = useState<HTMLAudioElement | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const idRef = useRef<string | null>(null);

  const onPlayback = useCallback((id: string, playing: boolean, element?: HTMLAudioElement) => {
    if (playing && element) {
      if (audioRef.current && audioRef.current !== element) audioRef.current.pause();
      audioRef.current = element;
      idRef.current = id;
      setAudio(element);
      setExchangeId(id);
      return;
    }
    setExchangeId((previous) => (previous === id ? null : previous));
    if (idRef.current === id && (!element || audioRef.current === element)) {
      idRef.current = null;
      audioRef.current = null;
      setAudio(null);
    }
  }, []);

  return { exchangeId, audio, onPlayback };
}

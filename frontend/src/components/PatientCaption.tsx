import { useEffect, useMemo, useState } from "react";
import { chunkAt, readingMs, splitCaption } from "./captionChunks";

interface Props {
  text: string;
  /** Audio being played for this text; chunks then follow its progress. */
  audio: HTMLAudioElement | null;
}

/**
 * Two-line subtitles: a long reply is shown chunk by chunk, synced to the audio
 * when there is one, otherwise advanced at reading speed. Click to skip ahead.
 */
export default function PatientCaption({ text, audio }: Props) {
  const chunks = useMemo(() => splitCaption(text), [text]);
  const [index, setIndex] = useState(0);

  useEffect(() => setIndex(0), [text]);

  useEffect(() => {
    if (!audio) return;
    const sync = () => {
      if (Number.isFinite(audio.duration) && audio.duration > 0) {
        setIndex(chunkAt(chunks, audio.currentTime / audio.duration));
      }
    };
    sync();
    audio.addEventListener("timeupdate", sync);
    audio.addEventListener("ended", sync);
    return () => {
      audio.removeEventListener("timeupdate", sync);
      audio.removeEventListener("ended", sync);
    };
  }, [audio, chunks]);

  useEffect(() => {
    if (audio || index >= chunks.length - 1) return;
    const next = setTimeout(() => setIndex((i) => Math.min(i + 1, chunks.length - 1)), readingMs(chunks[index]));
    return () => clearTimeout(next);
  }, [audio, index, chunks]);

  if (!chunks.length) return null;
  const many = chunks.length > 1;
  const advance = () => setIndex((i) => (i + 1) % chunks.length);
  return (
    <div className="caption-patient">
      {/* Screen readers get the whole reply once; the visible chunks are decorative. */}
      <span className="visually-hidden">{text}</span>
      <p key={index} className="caption-chunk" aria-hidden="true">{chunks[index]}</p>
      {many && (
        <button type="button" className="caption-progress" onClick={advance} aria-label="Show the next part of the answer">
          {chunks.map((chunk, i) => <span key={`${i}-${chunk.length}`} className={i === index ? "on" : undefined} />)}
        </button>
      )}
    </div>
  );
}

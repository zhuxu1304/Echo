import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import type { BranchDetail, ExchangeView } from "../types";
import type { TurnCoaching } from "../feedback/types";
import TurnCoach from "../feedback/TurnCoach";
import { api } from "../api";
import VoiceRecorder from "./VoiceRecorder";
import VoicePlayback from "./VoicePlayback";

interface Props {
  branch: BranchDetail | null;
  devMode: boolean;
  pendingText: string | null;
  selectedId: string | null;
  onSelect: (exchangeId: string) => void;
  onFork: (exchangeId: string) => void;
  onSend: (text: string) => Promise<boolean>;
  onReveal: (exchangeId: string) => Promise<boolean>;
  onPlayback: (id: string, playing: boolean, element?: HTMLAudioElement) => void;
  disabled?: boolean;
  /** The consultation dock owns input now; the transcript can render without its own composer. */
  showComposer?: boolean;
  /** Coach's notes per turn; only passed once results may be shown. */
  coaching?: TurnCoaching[];
}

const MAX_LENGTH = 1000;

export default function ChatView({ branch, devMode, pendingText, selectedId, onSelect, onFork, onSend, onReveal, onPlayback, disabled = false, showComposer = true, coaching }: Props) {
  const [draft, setDraft] = useState("");
  const [voiceAvailable, setVoiceAvailable] = useState(false);
  const [voiceBusy, setVoiceBusy] = useState(false);
  const listRef = useRef<HTMLDivElement>(null);
  const count = branch?.exchanges.length ?? 0;

  useEffect(() => {
    let active = true;
    api.voiceStatus().then((result) => { if (active) setVoiceAvailable(result.available); }).catch(() => {});
    return () => { active = false; };
  }, []);

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: "smooth" });
  }, [count, pendingText]);

  const submit = async (event?: FormEvent) => {
    event?.preventDefault();
    const text = draft.trim();
    if (!text || text.length > MAX_LENGTH || pendingText || voiceBusy || disabled || !branch || branch.exchanges.at(-1)?.playback === "partial") return;
    setDraft("");
    const ok = await onSend(text);
    if (!ok) setDraft(text);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void submit();
    }
  };

  if (!branch) return <div className="chat-list muted">Loading conversation…</div>;

  return (
    <>
      <div className="chat-list" ref={listRef}>
        {count === 0 && !pendingText && (
          <p className="empty-hint">
            The transcript appears here. Introduce yourself to start, e.g. "Hello, I'm Dr Lee. What brings you in today?"
          </p>
        )}
        {branch.exchanges.map((ex) => (
          <ExchangeBlock
            key={ex.id}
            exchange={ex}
            devMode={devMode}
            voiceAvailable={voiceAvailable}
            selected={ex.id === selectedId}
            isForkPoint={ex.id === branch.forked_from_exchange_id}
            onSelect={() => onSelect(ex.id)}
            onFork={() => onFork(ex.id)}
            onReveal={() => onReveal(ex.id)}
            disabled={disabled}
            onPlayback={onPlayback}
            coaching={coaching?.find((c) => c.exchange_id === ex.id)}
          />
        ))}
        {pendingText && (
          <>
            <div className="bubble student">{pendingText}</div>
            <div className="bubble patient typing">…</div>
          </>
        )}
      </div>
      {showComposer && <form className="composer" onSubmit={submit}>
        <textarea
          value={draft}
          maxLength={MAX_LENGTH}
          placeholder="Ask the patient a question… (Enter to send, Shift+Enter for a new line)"
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={onKeyDown}
          rows={2}
          disabled={disabled || branch.exchanges.at(-1)?.playback === "partial"}
        />
        <div className="composer-actions">
          {voiceAvailable && <VoiceRecorder disabled={disabled || Boolean(pendingText) || branch.exchanges.at(-1)?.playback === "partial"} onBusyChange={setVoiceBusy} onTranscript={(text) => setDraft((previous) => previous ? `${previous}\n${text}` : text)} />}
          <button type="submit" disabled={disabled || branch.exchanges.at(-1)?.playback === "partial" || !draft.trim() || draft.length > MAX_LENGTH || Boolean(pendingText) || voiceBusy}>Send</button>
        </div>
        {voiceAvailable && <small className="muted">Record, review the transcript, then send. Patient voices are AI-generated.</small>}
        {!voiceAvailable && <small className="muted">Voice is unavailable. Configure OPENAI_API_KEY on the server to enable it.</small>}
        {draft.length > MAX_LENGTH && <small className="warn-text">Please shorten the transcript to {MAX_LENGTH} characters.</small>}
      </form>}
    </>
  );
}

interface BlockProps {
  exchange: ExchangeView;
  devMode: boolean;
  voiceAvailable: boolean;
  selected: boolean;
  isForkPoint: boolean;
  onSelect: () => void;
  onFork: () => void;
  onReveal: () => Promise<boolean>;
  disabled: boolean;
  onPlayback: (id: string, playing: boolean, element?: HTMLAudioElement) => void;
  coaching?: TurnCoaching;
}

function ExchangeBlock({ exchange, devMode, voiceAvailable, selected, isForkPoint, onSelect, onFork, onReveal, disabled, onPlayback, coaching }: BlockProps) {
  const newFacts = exchange.debug.said.length;
  return (
    <div className={selected ? "exchange selected" : "exchange"}>
      <div className="turn-label">Turn {exchange.turn_number}</div>
      <div className="bubble student">{exchange.student_text}</div>
      <div className="bubble patient" onClick={onSelect}>
        {exchange.playback === "full" ? exchange.patient_text : <button type="button" className="link" onClick={(e) => { e.stopPropagation(); void onReveal(); }}>Read patient response</button>}
        {voiceAvailable && exchange.playback === "full" && <VoicePlayback exchangeId={exchange.id} disabled={disabled} onPlayback={onPlayback} />}
        <div className="bubble-meta">
          {exchange.playback === "partial" && <span className="badge warn">partially played</span>}
          {exchange.walked_out && <span className="badge warn">patient left</span>}
          {devMode && exchange.debug.fallback_used && <span className="badge warn">safe fallback</span>}
          {devMode && newFacts > 0 && <span className="badge ok">+{newFacts} fact{newFacts > 1 ? "s" : ""}</span>}
          {devMode && (
            <button className="link" onClick={(e) => { e.stopPropagation(); onSelect(); }}>
              Why?
            </button>
          )}
          {exchange.playback === "full" && !exchange.walked_out && (
            <button className="link fork" disabled={disabled} onClick={(e) => { e.stopPropagation(); onFork(); }}>
              ↩ Try a different question
            </button>
          )}
        </div>
      </div>
      {coaching && <TurnCoach coaching={coaching} defaultOpen={selected} />}
      {isForkPoint && <div className="fork-divider">⑂ This branch continues from here</div>}
    </div>
  );
}

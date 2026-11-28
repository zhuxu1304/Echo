import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import type { BranchDetail, ExchangeView } from "../types";

interface Props {
  branch: BranchDetail | null;
  devMode: boolean;
  pendingText: string | null;
  selectedId: string | null;
  onSelect: (exchangeId: string) => void;
  onFork: (exchangeId: string) => void;
  onSend: (text: string) => Promise<boolean>;
}

const MAX_LENGTH = 1000;

export default function ChatView({ branch, devMode, pendingText, selectedId, onSelect, onFork, onSend }: Props) {
  const [draft, setDraft] = useState("");
  const listRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const count = branch?.exchanges.length ?? 0;

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: "smooth" });
  }, [count, pendingText]);

  useEffect(() => {
    inputRef.current?.focus();
  }, [branch?.id]);

  const submit = async (event?: FormEvent) => {
    event?.preventDefault();
    const text = draft.trim();
    if (!text || pendingText || !branch) return;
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
            Introduce yourself and start the consultation, e.g. "Hello, I'm Dr Lee. What brings you in today?"
          </p>
        )}
        {branch.exchanges.map((ex) => (
          <ExchangeBlock
            key={ex.id}
            exchange={ex}
            devMode={devMode}
            selected={ex.id === selectedId}
            isForkPoint={ex.id === branch.forked_from_exchange_id}
            onSelect={() => onSelect(ex.id)}
            onFork={() => onFork(ex.id)}
          />
        ))}
        {pendingText && (
          <>
            <div className="bubble student">{pendingText}</div>
            <div className="bubble patient typing">…</div>
          </>
        )}
      </div>
      <form className="composer" onSubmit={submit}>
        <textarea
          ref={inputRef}
          value={draft}
          maxLength={MAX_LENGTH}
          placeholder="Ask the patient a question… (Enter to send, Shift+Enter for a new line)"
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={onKeyDown}
          rows={2}
        />
        <button type="submit" disabled={!draft.trim() || Boolean(pendingText)}>
          Send
        </button>
      </form>
    </>
  );
}

interface BlockProps {
  exchange: ExchangeView;
  devMode: boolean;
  selected: boolean;
  isForkPoint: boolean;
  onSelect: () => void;
  onFork: () => void;
}

function ExchangeBlock({ exchange, devMode, selected, isForkPoint, onSelect, onFork }: BlockProps) {
  const newFacts = exchange.debug.said.length;
  return (
    <div className={selected ? "exchange selected" : "exchange"}>
      <div className="turn-label">Turn {exchange.turn_number}</div>
      <div className="bubble student">{exchange.student_text}</div>
      <div className="bubble patient" onClick={onSelect}>
        {exchange.patient_text}
        <div className="bubble-meta">
          {exchange.playback === "partial" && <span className="badge warn">partially played</span>}
          {devMode && exchange.debug.fallback_used && <span className="badge warn">safe fallback</span>}
          {devMode && newFacts > 0 && <span className="badge ok">+{newFacts} fact{newFacts > 1 ? "s" : ""}</span>}
          {devMode && (
            <button className="link" onClick={(e) => { e.stopPropagation(); onSelect(); }}>
              Why?
            </button>
          )}
          {exchange.playback === "full" && (
            <button className="link fork" onClick={(e) => { e.stopPropagation(); onFork(); }}>
              ↩ Try a different question
            </button>
          )}
        </div>
      </div>
      {isForkPoint && <div className="fork-divider">⑂ This branch continues from here</div>}
    </div>
  );
}

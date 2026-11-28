import { useEffect, useState } from "react";
import { api, errorText } from "../api";
import type { SessionSummary } from "../types";

interface Props {
  coachingMode: boolean;
  busy: boolean;
  /** Opens a consultation, optionally on a given branch (default: the original). */
  onOpen: (sessionId: string, branchId?: string) => void;
  onRetry: (sessionId: string, exchangeId: string) => void;
}

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

function when(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? "" : dateFormat.format(date);
}

/** Past consultations from the chat history database: continue open ones, fork a retry of ended ones. */
export default function ChatHistory(props: Props) {
  const { coachingMode, busy, onOpen, onRetry } = props;
  const [items, setItems] = useState<SessionSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .listSessions()
      .then((list) => !cancelled && setItems(list))
      .catch((err) => !cancelled && setError(errorText(err)));
    return () => {
      cancelled = true;
    };
  }, []);

  if (error) return <p className="warn-text">Chat history unavailable: {error}</p>;
  if (!items || items.length === 0) return null;
  return (
    <section className="chat-history" aria-labelledby="chat-history-title">
      <h2 id="chat-history-title">Previous consultations</h2>
      <ul>
        {items.map((item) => (
          <HistoryItem key={item.id} item={item} coachingMode={coachingMode} busy={busy} onOpen={onOpen} onRetry={onRetry} />
        ))}
      </ul>
    </section>
  );
}

function HistoryItem({ item, coachingMode, busy, onOpen, onRetry }: Props & { item: SessionSummary }) {
  const open = item.status === "open";
  // The case title names the condition: keep it hidden until the attempt is over (blind practice).
  const showCase = coachingMode || !open;
  const resume = item.resume_branch_id;
  const retry = item.retry_exchange_id;
  return (
    <li className="history-item">
      <div className="history-main">
        <strong>
          {item.patient_name}, {item.patient_age}
          {showCase && <span className="history-case"> · {item.case_title}</span>}
        </strong>
        <small>
          {when(item.last_activity)} · {item.turns} {item.turns === 1 ? "turn" : "turns"}
          {item.branch_count > 1 && ` · ${item.branch_count} attempts`}
          {!open && item.diagnosis && ` · diagnosis: ${item.diagnosis}`}
        </small>
        {item.last_student_text && <small className="history-last">“{item.last_student_text}”</small>}
      </div>
      <span className={open ? "badge ok" : "badge"}>{open ? "In progress" : "Ended"}</span>
      {open && resume && (
        <button className="ghost" disabled={busy} onClick={() => onOpen(item.id, resume)}>
          Continue
        </button>
      )}
      {!open && (
        <button className="ghost" disabled={busy} onClick={() => onOpen(item.id)} title="Read the transcript and results">
          Review
        </button>
      )}
      {!open && retry && (
        <button className="ghost" disabled={busy} onClick={() => onRetry(item.id, retry)} title="Start a new attempt from the last turn">
          ⑂ Fork from last turn
        </button>
      )}
    </li>
  );
}

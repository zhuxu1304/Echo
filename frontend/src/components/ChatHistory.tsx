import { useEffect, useState } from "react";
import { api, errorText } from "../api";
import type { SessionSummary } from "../types";

interface Props {
  coachingMode: boolean;
  busy: boolean;
  onOpen: (item: SessionSummary) => void;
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
  const [deletingId, setDeletingId] = useState<string | null>(null);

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

  const remove = async (item: SessionSummary) => {
    const confirmed = window.confirm(
      `Delete the consultation with ${item.patient_name} from ${when(item.last_activity)}? ` +
      "This permanently removes the transcript and all attempts."
    );
    if (!confirmed) return;
    setDeletingId(item.id);
    setError(null);
    try {
      await api.deleteSession(item.id);
      setItems((current) => current?.filter(({ id }) => id !== item.id) ?? null);
      setItems(await api.listSessions());
    } catch (err) {
      setError(errorText(err));
    } finally {
      setDeletingId(null);
    }
  };

  if (!items?.length) return error ? <p className="warn-text" role="alert">{error}</p> : null;
  return (
    <section className="chat-history" aria-labelledby="chat-history-title">
      <h2 id="chat-history-title">Previous consultations</h2>
      {error && <p className="warn-text" role="alert">{error}</p>}
      <ul>
        {items.map((item) => (
          <HistoryItem key={item.id} item={item} coachingMode={coachingMode} busy={busy || deletingId !== null}
            onOpen={onOpen} onRetry={onRetry} onDelete={() => void remove(item)} deleting={deletingId === item.id} />
        ))}
      </ul>
    </section>
  );
}

function HistoryItem({ item, coachingMode, busy, onOpen, onRetry, onDelete, deleting }: Props & {
  item: SessionSummary;
  onDelete: () => void;
  deleting: boolean;
}) {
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
        <button className="ghost" disabled={busy} onClick={() => onOpen(item)}>
          Continue
        </button>
      )}
      {!open && (
        <button className="ghost" disabled={busy} onClick={() => onOpen(item)} title="Read the transcript and results">
          Review
        </button>
      )}
      {!open && retry && (
        <button className="ghost" disabled={busy} onClick={() => onRetry(item.id, retry)} title="Start a new attempt from the last turn">
          ⑂ Fork from last turn
        </button>
      )}
      <button type="button" className="ghost history-delete" disabled={busy} onClick={onDelete}
        aria-label={`Delete consultation with ${item.patient_name} from ${when(item.last_activity)}`}>
        {deleting ? "Deleting…" : "Delete"}
      </button>
    </li>
  );
}

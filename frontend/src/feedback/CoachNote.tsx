import type { Coaching } from "./types";

const ICON: Record<Coaching["kind"], string> = { strength: "✓", improve: "↗", info: "i" };
const KIND_LABEL: Record<Coaching["kind"], string> = { strength: "Went well", improve: "To improve", info: "Note" };

interface Props {
  note: Coaching;
  /** Jump to the turn this note refers to (omitted inside the transcript itself). */
  onJump?: (exchangeId: string) => void;
  compact?: boolean;
}

/** One piece of coaching: what happened, why it matters, and what to try instead. */
export default function CoachNote({ note, onJump, compact = false }: Props) {
  return (
    <div className={`coach-note coach-${note.kind}`}>
      <span className="coach-icon" aria-hidden="true">{ICON[note.kind]}</span>
      <div className="coach-body">
        <div className="coach-title">
          <span className="visually-hidden">{KIND_LABEL[note.kind]}: </span>
          {note.title}
          {onJump && note.exchange_id && note.turns.length > 0 && (
            <button type="button" className="link coach-turns" onClick={() => onJump(note.exchange_id as string)}>
              {note.turns.length === 1 ? `turn ${note.turns[0]}` : `turns ${note.turns.join(", ")}`}
            </button>
          )}
        </div>
        {!compact && note.quote && <q className="coach-quote">{note.quote}</q>}
        <p className="coach-detail">{note.detail}</p>
        {note.tip && <p className="coach-tip"><strong>Next time:</strong> {note.tip}</p>}
        {note.example && <p className="coach-example"><span>Try:</span> “{note.example}”</p>}
      </div>
    </div>
  );
}

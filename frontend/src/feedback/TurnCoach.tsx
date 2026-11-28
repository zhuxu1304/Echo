import CoachNote from "./CoachNote";
import type { TurnCoaching } from "./types";

function signed(n: number): string {
  return n > 0 ? `+${n}` : String(n);
}

/** Coach's margin notes under one transcript turn (shown after finishing). */
export default function TurnCoach({ coaching, defaultOpen }: { coaching: TurnCoaching; defaultOpen: boolean }) {
  const { notes, trust_change: trust, rapport_change: rapport } = coaching;
  const tone = trust + rapport > 0 ? "up" : trust + rapport < 0 ? "down" : "flat";
  return (
    <details className={`turn-coach tone-${tone}`} open={defaultOpen || undefined}>
      <summary>
        <span>Coach</span>
        <span className="turn-delta">Trust {signed(trust)} · Rapport {signed(rapport)}</span>
        {notes.length > 0 && <span className="muted small">{notes.length} note{notes.length > 1 ? "s" : ""}</span>}
      </summary>
      {notes.length === 0
        ? <p className="muted small">A neutral turn: nothing notable either way.</p>
        : notes.map((note) => <CoachNote key={note.title} note={note} compact />)}
    </details>
  );
}

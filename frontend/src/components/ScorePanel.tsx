import { useEffect, useState } from "react";
import { api, errorText } from "../api";
import type { ScoreCard } from "../types";

interface Props {
  branchId: string;
  headId: string | null;
  onJump: (exchangeId: string) => void;
}

export default function ScorePanel({ branchId, headId, onJump }: Props) {
  const [card, setCard] = useState<ScoreCard | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .score(branchId)
      .then((c) => !cancelled && setCard(c))
      .catch((err) => !cancelled && setError(errorText(err)));
    return () => {
      cancelled = true;
    };
  }, [branchId, headId]);

  if (error) return <p className="warn-text">{error}</p>;
  if (!card) return <p className="muted">Loading…</p>;

  return (
    <div className="score">
      <div className="score-hero">
        <span className="score-total">{card.total}</span>
        <span className="score-of">/ 100</span>
        <span className="score-grade">{card.grade}</span>
      </div>
      <div className="score-split">
        <div>
          <div className="small muted">History taken</div>
          <strong>{card.history_points}</strong> / {card.history_max}
          <div className="small muted">weighted facts {card.confirmed_weight}/{card.total_weight}</div>
        </div>
        <div>
          <div className="small muted">Communication</div>
          <strong>{card.communication_points}</strong> / {card.communication_max}
          <div className="small muted">{card.turns} turns</div>
        </div>
      </div>

      <p className="guide small">
        <strong>How this is scored:</strong> history (max {card.history_max}) counts the case facts the patient actually told you,
        weighted by how important they are. Communication (max {card.communication_max}) rewards good technique and deducts
        points for habits that make patients close up. Click a turn to see it in the transcript with the coach's notes.
      </p>

      <h3>Communication, turn by turn</h3>
      {card.items.length === 0 ? (
        <p className="muted small">No communication behaviours detected yet.</p>
      ) : (
        <ul className="score-items">
          {card.items.map((i, idx) => (
            <li key={`${i.exchange_id}-${i.signal}-${idx}`} className={i.points >= 0 ? "plus" : "minus"}>
              <span className="points">{i.points > 0 ? `+${i.points}` : i.points}</span>
              <span>
                {i.label}{" "}
                <button className="link" onClick={() => onJump(i.exchange_id)}>turn {i.turn_number}</button>
                <span className="small muted"> — "{i.student_text}"</span>
                {i.tip && <span className="score-tip">Next time: {i.tip}</span>}
              </span>
            </li>
          ))}
        </ul>
      )}

      {card.missed_key_areas.length > 0 && (
        <>
          <h3>Key areas not covered</h3>
          <p className="small muted">These hold information that matters for the diagnosis. The Feedback tab suggests how to ask.</p>
          <ul className="followups">
            {card.missed_key_areas.map((m) => <li key={m.topic_label}>{m.topic_label}</li>)}
          </ul>
        </>
      )}
    </div>
  );
}

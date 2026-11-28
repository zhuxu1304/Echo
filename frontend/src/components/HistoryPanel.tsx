import { useEffect, useState } from "react";
import { api, errorText } from "../api";
import type { GroupSummary, MissingStatus, StructuredHistory } from "../types";

interface Props {
  branchId: string;
  headId: string | null;
  onJump: (exchangeId: string) => void;
}

const STATUS_TEXT: Record<MissingStatus, string> = {
  not_asked: "not asked yet",
  asked_broadly: "asked broadly — try a more specific question",
  asked_not_disclosed: "asked, but the patient didn't open up — try another approach",
};

export default function HistoryPanel({ branchId, headId, onJump }: Props) {
  const [history, setHistory] = useState<StructuredHistory | null>(null);
  const [reveal, setReveal] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setReveal(false);
  }, [branchId]);

  useEffect(() => {
    let cancelled = false;
    api
      .history(branchId, reveal)
      .then((h) => !cancelled && setHistory(h))
      .catch((err) => !cancelled && setError(errorText(err)));
    return () => {
      cancelled = true;
    };
  }, [branchId, headId, reveal]);

  if (error) return <p className="warn-text">{error}</p>;
  if (!history) return <p className="muted">Loading…</p>;

  return (
    <div className="history">
      <p>
        Confirmed <strong>{history.confirmed_count}</strong> of {history.total_count} case facts on this branch.
        Built only from what the patient actually said.
      </p>
      <p className="guide small">
        <strong>How to read this:</strong> ✓ items are what you found out, as you would write them in the notes.
        ○ items are still open. <em>Not asked</em> means the topic never came up. <em>Asked broadly</em> means you need a
        specific follow-up question. <em>Didn't open up</em> means the patient did not trust you enough yet: show empathy or
        explain why you are asking, then ask again.
      </p>
      {history.sections.map((section) => (
        <section key={section.name}>
          <h3>{section.name}</h3>
          {section.groups.map((g) => (
            <GroupBlock key={g.group_id} group={g} onJump={onJump} />
          ))}
        </section>
      ))}
      <div className="reveal">
        {!reveal ? (
          <button className="ghost" onClick={() => setReveal(true)}>
            Reveal what was missed (spoils blind practice)
          </button>
        ) : (
          <>
            <h3>Missed facts</h3>
            <ul className="fact-list">
              {(history.revealed ?? []).map((r) => (
                <li key={r.fact_id}>
                  <span className="fact-topic">{r.topic_label}</span>
                  <span className="fact-statement">{r.statement}</span>
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
    </div>
  );
}

function GroupBlock({ group, onJump }: { group: GroupSummary; onJump: (id: string) => void }) {
  if (group.confirmed.length === 0 && group.missing.length === 0) return null;
  return (
    <div className="group">
      <div className="group-label">{group.label}</div>
      {group.confirmed.map((c) => (
        <div key={c.fact_id} className="confirmed">
          ✓ {c.statement}{" "}
          <button className="link" onClick={() => onJump(c.exchange_id)}>turn {c.turn_number}</button>
        </div>
      ))}
      {group.missing.length > 0 && (
        <div className="missing">
          {group.missing.map((m) => (
            <div key={m.topic_id} className={`missing-item status-${m.status}`}>
              ○ {m.label}: <span className="muted">{STATUS_TEXT[m.status]}</span>
              {m.description && <span className="missing-hint">About: {m.description}</span>}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

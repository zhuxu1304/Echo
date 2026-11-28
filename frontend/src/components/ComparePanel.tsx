import { useEffect, useState } from "react";
import { api, errorText } from "../api";
import type { BranchSide, BranchView, Comparison, FactEvidence, ScoreCard } from "../types";

interface Props {
  sessionId: string;
  branches: BranchView[];
  activeBranchId: string;
  showScores: (branchId: string) => boolean;
}

function defaultPair(branches: BranchView[], activeId: string): [string, string] | null {
  if (branches.length < 2) return null;
  const original = branches[0].id;
  const other = activeId !== original ? activeId : branches[branches.length - 1].id;
  return [original, other];
}

export default function ComparePanel({ sessionId, branches, activeBranchId, showScores }: Props) {
  const initial = defaultPair(branches, activeBranchId);
  const [a, setA] = useState(initial?.[0] ?? "");
  const [b, setB] = useState(initial?.[1] ?? "");
  const [result, setResult] = useState<Comparison | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!a || !b || a === b) {
      setResult(null);
      return;
    }
    let cancelled = false;
    setError(null);
    api
      .compare(sessionId, a, b)
      .then((r) => !cancelled && setResult(r))
      .catch((err) => !cancelled && setError(errorText(err)));
    return () => {
      cancelled = true;
    };
  }, [sessionId, a, b, branches]);

  if (!initial) {
    return <p className="muted">Click "↩ Try a different question" on any patient answer to create a second branch, then compare here.</p>;
  }

  const select = (value: string, onChange: (v: string) => void) => (
    <select value={value} onChange={(e) => onChange(e.target.value)}>
      {branches.map((br) => (
        <option key={br.id} value={br.id}>{br.name}</option>
      ))}
    </select>
  );

  return (
    <div className="compare">
      <div className="compare-pickers">
        A {select(a, setA)} vs B {select(b, setB)}
      </div>
      {a === b && <p className="muted">Pick two different branches.</p>}
      {error && <p className="warn-text">{error}</p>}
      {result && showScores(a) && showScores(b) && <ScoreDiff a={a} b={b} branches={branches} />}
      {result && <ComparisonView result={result} />}
    </div>
  );
}

function ComparisonView({ result }: { result: Comparison }) {
  return (
    <>
      <p className="small muted">
        Shared first {result.fork_turn} turn{result.fork_turn === 1 ? "" : "s"}; {result.in_both.length} facts confirmed on both.
      </p>
      <div className="divergence">
        <Divergence label="A" side={result.a} turn={result.fork_turn + 1} />
        <Divergence label="B" side={result.b} turn={result.fork_turn + 1} />
      </div>
      <Gains label="A" side={result.a} />
      <Gains label="B" side={result.b} />
    </>
  );
}

function Divergence({ label, side, turn }: { label: string; side: BranchSide; turn: number }) {
  return (
    <div className="divergence-col">
      <div className="small muted">{label} · {side.name} · turn {turn}</div>
      {side.first_after_fork ? (
        <div className="quote">"{side.first_after_fork.student_text}"</div>
      ) : (
        <div className="muted small">(no further questions)</div>
      )}
    </div>
  );
}

function Evidence({ e }: { e: FactEvidence }) {
  return (
    <li>
      <div className="fact-statement">{e.statement}</div>
      <div className="small">
        gained at turn {e.turn_number} by asking <span className="quote">"{e.student_text}"</span>
      </div>
      <div className="small muted">Patient: "{e.patient_text}"</div>
    </li>
  );
}

function Gains({ label, side }: { label: string; side: BranchSide }) {
  return (
    <section className="gains">
      <h3>
        Only in {label} · {side.name} <span className="muted small">({side.confirmed_count} facts total)</span>
      </h3>
      {side.only_here.length === 0 ? (
        <p className="muted small">Nothing beyond the other branch.</p>
      ) : (
        <ul className="evidence-list">{side.only_here.map((e) => <Evidence key={e.fact_id} e={e} />)}</ul>
      )}
      {side.followups.length > 0 && (
        <>
          <h4>Worth following up</h4>
          <ul className="followups">
            {side.followups.map((f) => (
              <li key={f.group_label}>
                <strong>{f.group_label}</strong>: confirmed at turn {f.anchor.turn_number}; not yet explored —{" "}
                {f.unexplored.join(", ")}
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

function ScoreDiff({ a, b, branches }: { a: string; b: string; branches: BranchView[] }) {
  const [cards, setCards] = useState<[ScoreCard, ScoreCard] | null>(null);
  useEffect(() => {
    let cancelled = false;
    Promise.all([api.score(a), api.score(b)])
      .then(([x, y]) => !cancelled && setCards([x, y]))
      .catch(() => !cancelled && setCards(null));
    return () => {
      cancelled = true;
    };
  }, [a, b, branches]);
  if (!cards) return null;
  const name = (id: string) => branches.find((br) => br.id === id)?.name ?? id;
  const diff = cards[1].total - cards[0].total;
  return (
    <div className="score-diff">
      <span>{name(a)}: <strong>{cards[0].total}</strong></span>
      <span>{name(b)}: <strong>{cards[1].total}</strong></span>
      <span className="muted small">B {diff >= 0 ? `+${diff}` : diff} points vs A</span>
    </div>
  );
}

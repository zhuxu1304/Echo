import { useEffect, useState } from "react";
import { api, errorText } from "../api";
import type { GodFact, GodView, TimelinePoint } from "../types";
import ApiUsage from "./ApiUsage";
import Meter from "./Meter";

interface Props {
  sessionId: string;
  branchId: string;
  headId: string | null;
  onJump: (exchangeId: string) => void;
}

export default function GodViewPanel({ sessionId, branchId, headId, onJump }: Props) {
  const [view, setView] = useState<GodView | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .godView(branchId)
      .then((v) => !cancelled && setView(v))
      .catch((err) => !cancelled && setError(errorText(err)));
    return () => {
      cancelled = true;
    };
  }, [branchId, headId]);

  if (error) return <p className="warn-text">{error}</p>;
  if (!view) return <p className="muted">Loading…</p>;
  const p = view.persona;
  const said = view.facts.filter((f) => f.status === "said").length;

  return (
    <div className="god">
      <section>
        <h3>Case</h3>
        <p><strong>{view.case_title}</strong> — {view.working_diagnosis}</p>
        <p className="small muted">{view.summary}</p>
      </section>

      <section>
        <h3>Persona: {p.label}</h3>
        <p className="small">{p.summary}</p>
        <Meter label="Trust" value={view.trust} threshold={p.trust_threshold} thresholdLabel={`L3 facts unlock at ${p.trust_threshold}`} />
        <Meter label="Rapport" value={view.rapport} />
        <p className="small muted">
          Start: trust {view.initial_trust}, rapport {view.initial_rapport} (seed {view.seed}).
          L3 facts need trust ≥ {p.trust_threshold}.
          {p.sensitive_groups.length > 0 && ` Sensitive (${p.sensitive_groups.join(", ")}) need ≥ ${p.sensitive_threshold}.`}
        </p>
      </section>

      <ApiUsage sessionId={sessionId} headId={headId} />

      <section>
        <h3>Trust &amp; rapport per turn</h3>
        <Timeline points={view.timeline} onJump={onJump} />
      </section>

      <section>
        <h3>All facts ({said}/{view.facts.length} said on this branch)</h3>
        <FactTable facts={view.facts} />
      </section>
    </div>
  );
}

function fmt(n: number): string {
  return n > 0 ? `+${n}` : String(n);
}

function Timeline({ points, onJump }: { points: TimelinePoint[]; onJump: (id: string) => void }) {
  if (points.length === 0) return <p className="muted small">No turns yet.</p>;
  return (
    <table className="data-table">
      <thead>
        <tr><th>Turn</th><th>Signals</th><th>Trust</th><th>Rapport</th></tr>
      </thead>
      <tbody>
        {points.map((pt) => {
          const dt = Object.values(pt.deltas).reduce((s, d) => s + d[0], 0);
          const dr = Object.values(pt.deltas).reduce((s, d) => s + d[1], 0);
          return (
            <tr key={pt.exchange_id}>
              <td><button className="link" onClick={() => onJump(pt.exchange_id)}>{pt.turn}</button></td>
              <td className="small">{pt.signals.join(", ") || "—"}</td>
              <td>{pt.trust} <span className="muted small">({fmt(dt)})</span></td>
              <td>{pt.rapport} <span className="muted small">({fmt(dr)})</span></td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

function FactTable({ facts }: { facts: GodFact[] }) {
  const sections = [...new Set(facts.map((f) => f.section))];
  return (
    <>
      {sections.map((section) => (
        <div key={section} className="god-section">
          <div className="group-label">{section}</div>
          <ul className="fact-list">
            {facts.filter((f) => f.section === section).map((f) => (
              <li key={f.id} className={f.status === "said" ? "fact-said" : "fact-locked"}>
                <span className={`level level-${f.level}`}>{f.level}</span>
                <span className="fact-topic">
                  {f.status === "said" ? `✓ turn ${f.said_turn}` : "locked"} · {f.topic_label} · weight {f.weight}
                </span>
                <span className="fact-statement">{f.statement}</span>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </>
  );
}

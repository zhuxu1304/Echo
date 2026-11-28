import type { ExchangeView, FactView } from "../types";

function FactList({ facts, empty }: { facts: FactView[]; empty: string }) {
  if (facts.length === 0) return <p className="muted small">{empty}</p>;
  return (
    <ul className="fact-list">
      {facts.map((f) => (
        <li key={f.id}>
          <span className={`level level-${f.level}`}>{f.level}</span>
          <span className="fact-topic">{f.topic_label}</span>
          <span className="fact-statement">{f.statement}</span>
          {f.reason && <span className="fact-reason">{f.reason}</span>}
        </li>
      ))}
    </ul>
  );
}

export default function DebugPanel({ exchange }: { exchange: ExchangeView | null }) {
  if (!exchange) {
    return <p className="muted">Ask a question, then click "Why?" on an answer to see how the patient engine decided.</p>;
  }
  const d = exchange.debug;
  return (
    <div className="debug">
      <p className="muted small">Turn {exchange.turn_number} · developer view (spoils the case)</p>

      <h3>① What the student asked</h3>
      <div className="chips">
        {d.topic_labels.map((label) => (
          <span key={label} className="chip">{label}</span>
        ))}
        {d.empathy && <span className="chip empathy">empathy</span>}
        {d.needs_clarification && <span className="chip warn">ambiguous</span>}
      </div>
      {d.classifier_note && <p className="small muted">{d.classifier_note}</p>}

      <h3>② What the program allowed</h3>
      <FactList facts={d.allowed_new} empty="No new facts allowed this turn." />
      {d.withheld.length > 0 && (
        <>
          <h4>Withheld (needs empathy first)</h4>
          <FactList facts={d.withheld} empty="" />
        </>
      )}
      {d.deferred.length > 0 && (
        <>
          <h4>Kept vague (ask more specifically)</h4>
          <FactList facts={d.deferred} empty="" />
        </>
      )}

      <h3>③ What the patient actually said</h3>
      <FactList facts={d.said} empty="No new facts confirmed in this answer." />

      <h3>Checks</h3>
      {d.attempts.map((a, i) => (
        <div key={i} className={a.accepted ? "attempt ok" : "attempt rejected"}>
          <div className="attempt-head">
            Attempt {i + 1}: {a.accepted ? "accepted" : "rejected"}
            {!a.verified && <span className="muted small"> · verifier skipped</span>}
          </div>
          {!a.accepted && <div className="attempt-reply">"{a.reply}"</div>}
          {[...a.illegal_fact_ids, ...a.leaked_fact_ids].length > 0 && (
            <div className="small">Leak: {[...a.illegal_fact_ids, ...a.leaked_fact_ids].join(", ")}</div>
          )}
          {a.disputed_fact_ids.length > 0 && (
            <div className="small muted">
              Claimed but not actually said:{" "}
              {a.disputed_fact_ids
                .map((id) => (a.dispute_reasons[id] ? `${id} (${a.dispute_reasons[id]})` : id))
                .join(", ")}
            </div>
          )}
          {a.contradictions.map((c) => <div key={c} className="small">Contradiction: {c}</div>)}
          {a.fabrications.map((f) => <div key={f} className="small">Invented: {f}</div>)}
        </div>
      ))}
      {d.fallback_used && <p className="small warn-text">Both attempts failed checks: a safe fallback line was used.</p>}

      {d.usage.length > 0 && (
        <>
          <h3>Tokens</h3>
          <div className="timings">
            {d.usage.map((u, i) => (
              <span key={`${u.stage}-${i}`}>
                {u.stage}: <strong>{u.input_tokens}</strong> in ({u.cached_tokens} cached) / {u.output_tokens} out
                {u.cost_usd !== null && ` · $${u.cost_usd.toFixed(4)}`}
              </span>
            ))}
          </div>
        </>
      )}

      <h3>Timings</h3>
      <div className="timings">
        {Object.entries(d.timings_ms).map(([k, v]) => (
          <span key={k}>{k}: <strong>{v} ms</strong></span>
        ))}
      </div>
    </div>
  );
}

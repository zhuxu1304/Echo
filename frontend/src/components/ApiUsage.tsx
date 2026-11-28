import { useEffect, useState } from "react";
import { api } from "../api";
import type { UsageSummary } from "../types";

interface Props {
  sessionId: string;
  headId: string | null;
}

function money(summary: UsageSummary): string {
  const value = `$${summary.cost_usd.toFixed(4)}`;
  return summary.cost_complete ? value : `${value}+ (some models unpriced)`;
}

/** Token usage and estimated API cost for this session and overall (developer mode). */
export default function ApiUsage({ sessionId, headId }: Props) {
  const [rows, setRows] = useState<[string, UsageSummary][] | null>(null);

  useEffect(() => {
    let cancelled = false;
    Promise.all([api.usage(sessionId), api.usage()])
      .then(([mine, all]) => {
        if (!cancelled) setRows([["This session", mine], ["All sessions", all]]);
      })
      .catch(() => undefined); // informational only; the god view works without it
    return () => {
      cancelled = true;
    };
  }, [sessionId, headId]);

  if (!rows) return null;
  return (
    <section>
      <h3>API usage (estimated cost)</h3>
      <table className="data-table">
        <thead>
          <tr><th></th><th>Calls</th><th>Input (cached)</th><th>Output</th><th>Cost</th></tr>
        </thead>
        <tbody>
          {rows.map(([label, u]) => (
            <tr key={label}>
              <td>{label}</td>
              <td>{u.calls}</td>
              <td>{u.input_tokens} ({u.cached_tokens})</td>
              <td>{u.output_tokens}</td>
              <td>{money(u)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="small muted">Token counts are exact; costs use list prices and are estimates.</p>
    </section>
  );
}

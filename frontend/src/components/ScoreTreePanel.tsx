import { useEffect, useState } from "react";
import { api, errorText } from "../api";
import type { BranchTimeline, ScoreTree, TurnScore } from "../types";

interface Props {
  sessionId: string;
  /** Changes whenever any branch gets a new turn, so the tree reloads. */
  refreshKey: string;
  activeBranchId: string;
  showScores: (branchId: string) => boolean;
  onJump: (branchId: string, exchangeId: string) => void;
}

interface CellGroup {
  branches: BranchTimeline[];
  point: TurnScore | null;
}

/** Consecutive branches that share the same exchange at this turn are merged into one cell. */
function groupRow(branches: BranchTimeline[], turn: number): CellGroup[] {
  const groups: CellGroup[] = [];
  for (const b of branches) {
    const point = b.points[turn - 1] ?? null;
    const last = groups[groups.length - 1];
    if (last && point && last.point && last.point.exchange_id === point.exchange_id) {
      last.branches.push(b);
    } else {
      groups.push({ branches: [b], point });
    }
  }
  return groups;
}

function signed(n: number): string {
  return n > 0 ? `+${n}` : String(n);
}

function describe(point: TurnScore): string {
  const parts = [`Turn ${point.turn}: "${point.student_text}"`, `Score ${point.total} (${signed(point.delta)})`];
  if (point.gained.length) parts.push(`New: ${point.gained.join(", ")}`);
  if (point.signals.length) parts.push(`Signals: ${point.signals.join(", ")}`);
  parts.push(`Trust ${point.trust}, rapport ${point.rapport}`);
  return parts.join("\n");
}

export default function ScoreTreePanel({ sessionId, refreshKey, activeBranchId, showScores, onJump }: Props) {
  const [tree, setTree] = useState<ScoreTree | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .scoreTree(sessionId)
      .then((t) => !cancelled && setTree(t))
      .catch((err) => !cancelled && setError(errorText(err)));
    return () => {
      cancelled = true;
    };
  }, [sessionId, refreshKey]);

  if (error) return <p className="warn-text">{error}</p>;
  if (!tree) return null;

  const branches = tree.branches;
  const original = branches.find((b) => b.is_original) ?? branches[0];
  const maxTurns = Math.max(0, ...branches.map((b) => b.points.length));
  const visible = (group: CellGroup) => group.branches.some((b) => showScores(b.branch_id));

  return (
    <section className="score-tree">
      <h3>Score history across branches</h3>
      <p className="small muted">
        Turns before a fork keep their scores. The original conversation is the official first attempt; forks are
        practice, compared at the same number of turns.
      </p>
      <div className="score-tree-scroll">
        <table className="data-table tree-table">
          <thead>
            <tr>
              <th>Turn</th>
              {branches.map((b) => (
                <th key={b.branch_id} className={b.branch_id === activeBranchId ? "active-col" : ""}>
                  {b.name}
                  <div className="small muted">{b.is_original ? "Official" : `Practice · fork at ${b.fork_turn}`}</div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr>
              <td className="muted">Start</td>
              <td colSpan={branches.length} className="shared muted">{tree.initial_total}</td>
            </tr>
            {Array.from({ length: maxTurns }, (_, i) => i + 1).map((turn) => (
              <tr key={turn}>
                <td className="muted">{turn}</td>
                {groupRow(branches, turn).map((group) => {
                  const key = `${turn}-${group.branches[0].branch_id}`;
                  const span = group.branches.length;
                  if (!group.point) return <td key={key} colSpan={span} />;
                  const shared = span > 1;
                  const diverges = !shared && group.branches[0].fork_turn > 0 && turn === group.branches[0].fork_turn + 1;
                  const cls = [shared ? "shared" : "", diverges ? "diverge" : ""].join(" ").trim();
                  if (!visible(group)) {
                    return <td key={key} colSpan={span} className={cls}><span className="muted small">in progress</span></td>;
                  }
                  const point = group.point;
                  return (
                    <td key={key} colSpan={span} className={cls}>
                      <button
                        className="tree-cell"
                        title={describe(point)}
                        onClick={() => onJump(group.branches[0].branch_id, point.exchange_id)}
                      >
                        <strong>{point.total}</strong>
                        <span className={point.delta >= 0 ? "delta up" : "delta down"}>{signed(point.delta)}</span>
                      </button>
                    </td>
                  );
                })}
              </tr>
            ))}
            <tr className="tree-final">
              <td>Final</td>
              {branches.map((b) => (
                <td key={b.branch_id}>
                  {showScores(b.branch_id) ? (
                    <FinalCell branch={b} original={original} compare={showScores(original.branch_id)} />
                  ) : (
                    <span className="muted small">in progress</span>
                  )}
                </td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  );
}

interface FinalProps {
  branch: BranchTimeline;
  original: BranchTimeline;
  /** Only compare with the official attempt once its score may be shown (no leak). */
  compare: boolean;
}

function FinalCell({ branch, original, compare }: FinalProps) {
  if (branch.points.length === 0) return <span className="muted small">no turns</span>;
  if (branch.is_original || !compare) return <strong>{branch.final_total}</strong>;
  const n = branch.points.length;
  const reference = original.points[Math.min(n, original.points.length) - 1];
  if (!reference) return <strong>{branch.final_total}</strong>;
  const sameLength = original.points.length >= n;
  return (
    <span>
      <strong>{branch.final_total}</strong>{" "}
      <span className={branch.final_total - reference.total >= 0 ? "delta up" : "delta down"}>
        {signed(branch.final_total - reference.total)}
      </span>
      <div className="small muted">vs official {sameLength ? `at turn ${n}` : "final"}</div>
    </span>
  );
}

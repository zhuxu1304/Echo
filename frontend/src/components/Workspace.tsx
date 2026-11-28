import { useEffect, useState } from "react";
import { useSession } from "../hooks/useSession";
import type { BranchDetail, SessionView } from "../types";
import BranchTabs from "./BranchTabs";
import ChatView from "./ChatView";
import ComparePanel from "./ComparePanel";
import DebugPanel from "./DebugPanel";
import GodViewPanel from "./GodViewPanel";
import HistoryPanel from "./HistoryPanel";
import Meter from "./Meter";
import ScorePanel from "./ScorePanel";

type Tab = "god" | "debug" | "score" | "history" | "compare";

const TAB_LABELS: Record<Tab, string> = {
  god: "God view",
  debug: "Why this answer",
  score: "Score",
  history: "Structured history",
  compare: "Compare branches",
};

interface Props {
  initial: SessionView;
  devMode: boolean;
}

function currentMood(session: SessionView, branch: BranchDetail | null): [number, number] {
  const last = [...(branch?.exchanges ?? [])].reverse().find((e) => e.debug.relationship);
  const rel = last?.debug.relationship;
  return rel ? [rel.trust_after, rel.rapport_after] : [session.initial_trust, session.initial_rapport];
}

export default function Workspace({ initial, devMode }: Props) {
  const ctrl = useSession(initial);
  const tabs: Tab[] = devMode ? ["god", "debug", "score", "history", "compare"] : ["score", "history", "compare"];
  const [tab, setTab] = useState<Tab>(tabs[0]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [finished, setFinished] = useState<ReadonlySet<string>>(new Set());

  const branch = ctrl.branch && ctrl.branch.id === ctrl.activeBranchId ? ctrl.branch : null;
  const isFinished = finished.has(ctrl.activeBranchId);
  const canSeeResults = devMode || isFinished;

  useEffect(() => {
    if (!tabs.includes(tab)) setTab(tabs[0]);
  }, [devMode]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    setSelectedId(branch?.head_exchange_id ?? null);
  }, [branch?.id, branch?.head_exchange_id]);

  const finish = () => {
    setFinished((prev) => new Set([...prev, ctrl.activeBranchId]));
    setTab("score");
  };

  const selected = branch?.exchanges.find((e) => e.id === selectedId) ?? null;
  const [trust, rapport] = currentMood(ctrl.session, branch);
  const s = ctrl.session;

  return (
    <main className="workspace">
      <section className="chat-column">
        <div className="chat-header">
          <div>
            <strong>{s.patient_name}</strong>, {s.patient_age}
            <span className="muted"> · {s.setting}</span>
            {devMode && <span className="dev-tag"> {s.case_title} · {s.persona_label}</span>}
          </div>
          <div className="chat-header-right">
            {devMode && (
              <div className="header-meters">
                <Meter label="Trust" value={trust} />
                <Meter label="Rapport" value={rapport} />
              </div>
            )}
            {!devMode && !isFinished && (branch?.exchanges.length ?? 0) > 0 && (
              <button className="primary small-btn" onClick={finish}>Finish consultation</button>
            )}
          </div>
        </div>
        <BranchTabs branches={s.branches} activeId={ctrl.activeBranchId} onSelect={ctrl.selectBranch} />
        {ctrl.error && (
          <div className="banner error" onClick={ctrl.clearError}>
            {ctrl.error} <span className="small">(click to dismiss)</span>
          </div>
        )}
        <ChatView
          branch={branch}
          devMode={devMode}
          pendingText={ctrl.pendingText}
          selectedId={selectedId}
          onSelect={setSelectedId}
          onFork={ctrl.fork}
          onSend={ctrl.send}
        />
      </section>
      <aside className="side-column">
        <nav className="tabs">
          {tabs.map((t) => (
            <button key={t} className={tab === t ? "active" : ""} onClick={() => setTab(t)}>
              {TAB_LABELS[t]}
            </button>
          ))}
        </nav>
        <div className="panel">
          {tab === "god" && branch && (
            <GodViewPanel sessionId={s.id} branchId={branch.id} headId={branch.head_exchange_id} onJump={setSelectedId} />
          )}
          {tab === "debug" && <DebugPanel exchange={selected} />}
          {(tab === "score" || tab === "history") && !canSeeResults && (
            <LockedResults hasTurns={(branch?.exchanges.length ?? 0) > 0} onFinish={finish} />
          )}
          {tab === "score" && canSeeResults && branch && (
            <ScorePanel branchId={branch.id} headId={branch.head_exchange_id} onJump={setSelectedId} />
          )}
          {tab === "history" && canSeeResults && branch && (
            <HistoryPanel branchId={branch.id} headId={branch.head_exchange_id} onJump={setSelectedId} />
          )}
          {tab === "compare" && (
            <ComparePanel
              sessionId={s.id}
              branches={s.branches}
              activeBranchId={ctrl.activeBranchId}
              showScores={(id) => devMode || finished.has(id)}
            />
          )}
        </div>
      </aside>
    </main>
  );
}

function LockedResults({ hasTurns, onFinish }: { hasTurns: boolean; onFinish: () => void }) {
  return (
    <div className="locked">
      <p>Your score and structured history appear when you finish the consultation.</p>
      {hasTurns ? (
        <button className="primary" onClick={onFinish}>Finish consultation</button>
      ) : (
        <p className="muted small">Start by greeting the patient.</p>
      )}
    </div>
  );
}

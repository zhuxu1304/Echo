import { useEffect, useRef, useState } from "react";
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
import VoiceConversation from "./VoiceConversation";

type Tab = "conversation" | "god" | "debug" | "score" | "history" | "compare";

const TAB_LABELS: Record<Tab, string> = {
  conversation: "Conversation",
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
  const tabs: Tab[] = devMode ? ["conversation", "god", "debug", "score", "history", "compare"] : ["conversation", "score", "history", "compare"];
  const [tab, setTab] = useState<Tab>(tabs[0]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [finished, setFinished] = useState<ReadonlySet<string>>(new Set());
  const [voiceActive, setVoiceActive] = useState(false);
  const [replayExchangeId, setReplayExchangeId] = useState<string | null>(null);
  const [replayAudio, setReplayAudio] = useState<HTMLAudioElement | null>(null);
  const replayAudioRef = useRef<HTMLAudioElement | null>(null);
  const replayIdRef = useRef<string | null>(null);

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
  const replayIndex = branch?.exchanges.findIndex((ex) => ex.id === replayExchangeId) ?? -1;
  const replayRelationship = replayIndex >= 0 ? branch?.exchanges.slice(0, replayIndex + 1).reverse().find((ex) => ex.debug.relationship)?.debug.relationship : null;
  const avatarTrust = replayIndex >= 0 ? (replayRelationship?.trust_after ?? ctrl.session.initial_trust) : trust;
  const avatarRapport = replayIndex >= 0 ? (replayRelationship?.rapport_after ?? ctrl.session.initial_rapport) : rapport;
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
              <button className="primary small-btn" disabled={voiceActive} onClick={finish}>Finish consultation</button>
            )}
          </div>
        </div>
        <BranchTabs branches={s.branches} activeId={ctrl.activeBranchId} onSelect={ctrl.selectBranch} disabled={voiceActive || Boolean(ctrl.pendingText)} />
        {ctrl.error && (
          <div className="banner error" onClick={ctrl.clearError}>
            {ctrl.error} <span className="small">(click to dismiss)</span>
          </div>
        )}
        {branch && <VoiceConversation key={branch.id} patientName={s.patient_name} patientAge={s.patient_age}
          caseId={s.case_id} personaId={s.persona_id} trust={avatarTrust} rapport={avatarRapport} replaying={replayIndex >= 0} replayAudio={replayAudio}
          pending={branch.exchanges.at(-1)?.playback === "partial" ? branch.exchanges.at(-1)! : null}
          onSend={ctrl.sendVoice} onComplete={ctrl.completePlayback} onActiveChange={setVoiceActive} />}
      </section>
      <aside className="side-column">
        <div className="review-heading"><div><span className="review-eyebrow">YOUR WORKSPACE</span><h2>Consultation notes</h2></div><span className="review-icon" aria-hidden="true">✳</span></div>
        <nav className="tabs" aria-label="Consultation workspace">
          {tabs.map((t) => (
            <button key={t} className={tab === t ? "active" : ""} aria-current={tab === t ? "page" : undefined} onClick={() => setTab(t)}>
              {TAB_LABELS[t]}
            </button>
          ))}
        </nav>
        <div className="transcript-content" hidden={tab !== "conversation"}>
          <div className="transcript-bar"><strong>Conversation transcript</strong><span className="muted">{branch?.exchanges.length ?? 0} turns</span></div>
          <ChatView
          key={ctrl.activeBranchId}
          branch={branch}
          devMode={devMode}
          pendingText={ctrl.pendingText}
          selectedId={selectedId}
          onSelect={setSelectedId}
          onFork={ctrl.fork}
          onSend={ctrl.send}
          onReveal={ctrl.completePlayback}
          onPlayback={(id, playing, element) => {
            if (playing && element) {
              if (replayAudioRef.current && replayAudioRef.current !== element) replayAudioRef.current.pause();
              replayAudioRef.current = element;
              replayIdRef.current = id;
              setReplayAudio(element);
              setReplayExchangeId(id);
            } else {
              setReplayExchangeId((previous) => previous === id ? null : previous);
              if (replayIdRef.current === id && (!element || replayAudioRef.current === element)) {
                replayIdRef.current = null;
                replayAudioRef.current = null;
                setReplayAudio(null);
              }
            }
          }}
          disabled={voiceActive}
          />
        </div>
        {tab !== "conversation" && <div className="panel">
          {tab === "god" && branch && (
            <GodViewPanel key={`${branch.id}:${branch.exchanges.at(-1)?.playback}`} sessionId={s.id} branchId={branch.id} headId={branch.head_exchange_id} onJump={setSelectedId} />
          )}
          {tab === "debug" && <DebugPanel exchange={selected} />}
          {(tab === "score" || tab === "history") && !canSeeResults && (
            <LockedResults hasTurns={(branch?.exchanges.length ?? 0) > 0} onFinish={finish} disabled={voiceActive} />
          )}
          {tab === "score" && canSeeResults && branch && (
            <ScorePanel key={`${branch.id}:${branch.exchanges.at(-1)?.playback}`} branchId={branch.id} headId={branch.head_exchange_id} onJump={setSelectedId} />
          )}
          {tab === "history" && canSeeResults && branch && (
            <HistoryPanel key={`${branch.id}:${branch.exchanges.at(-1)?.playback}`} branchId={branch.id} headId={branch.head_exchange_id} onJump={setSelectedId} />
          )}
          {tab === "compare" && (
            <ComparePanel
              key={`${branch?.id}:${branch?.exchanges.at(-1)?.playback}`}
              sessionId={s.id}
              branches={s.branches}
              activeBranchId={ctrl.activeBranchId}
              showScores={(id) => devMode || finished.has(id)}
            />
          )}
        </div>}
      </aside>
    </main>
  );
}

function LockedResults({ hasTurns, onFinish, disabled }: { hasTurns: boolean; onFinish: () => void; disabled: boolean }) {
  return (
    <div className="locked">
      <p>Your score and structured history appear when you finish the consultation.</p>
      {hasTurns ? (
        <button className="primary" disabled={disabled} onClick={onFinish}>Finish consultation</button>
      ) : (
        <p className="muted small">Start by greeting the patient.</p>
      )}
    </div>
  );
}

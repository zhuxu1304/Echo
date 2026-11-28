import { useEffect, useState } from "react";
import { useReplayAudio } from "../hooks/useReplayAudio";
import { useSession } from "../hooks/useSession";
import type { ExchangeView, SessionView } from "../types";
import BranchTabs from "./BranchTabs";
import ChatView from "./ChatView";
import ComparePanel from "./ComparePanel";
import DebugPanel from "./DebugPanel";
import GodViewPanel from "./GodViewPanel";
import HistoryPanel from "./HistoryPanel";
import Meter from "./Meter";
import NotesTabs, { panelId, tabId } from "./NotesTabs";
import ScorePanel from "./ScorePanel";
import ScoreTreePanel from "./ScoreTreePanel";
import TextComposer from "./TextComposer";
import VoiceConversation from "./VoiceConversation";
import DebriefCard from "../feedback/DebriefCard";
import DiagnosisDialog from "../feedback/DiagnosisDialog";
import FeedbackPanel from "../feedback/FeedbackPanel";
import { useDebrief } from "../feedback/useDebrief";

type Tab = "transcript" | "feedback" | "god" | "debug" | "score" | "history" | "compare";

const TAB_LABELS: Record<Tab, string> = {
  transcript: "Transcript",
  feedback: "Feedback",
  god: "God view",
  debug: "Why?",
  score: "Score",
  history: "History",
  compare: "Compare",
};
const DEV_TABS: readonly Tab[] = ["transcript", "feedback", "god", "debug", "score", "history", "compare"];
const STUDENT_TABS: readonly Tab[] = ["transcript", "feedback", "score", "history", "compare"];
/** Tabs that would spoil blind practice: hidden until the student finishes. */
const RESULT_TABS: readonly Tab[] = ["feedback", "score", "history"];

interface Props {
  initial: SessionView;
  /** Branch to open first, e.g. when continuing a consultation from the chat history. */
  initialBranchId?: string;
  devMode: boolean;
}

function moodAt(session: SessionView, exchanges: ExchangeView[]): [number, number] {
  const rel = [...exchanges].reverse().find((e) => e.debug.relationship)?.debug.relationship;
  return rel ? [rel.trust_after, rel.rapport_after] : [session.initial_trust, session.initial_rapport];
}

export default function Workspace({ initial, initialBranchId, devMode }: Props) {
  const ctrl = useSession(initial, initialBranchId);
  const replay = useReplayAudio();
  const tabs = devMode ? DEV_TABS : STUDENT_TABS;
  const [tab, setTab] = useState<Tab>("transcript");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [pendingJump, setPendingJump] = useState<{ branchId: string; exchangeId: string } | null>(null);
  const [voiceActive, setVoiceActive] = useState(false);
  const [showDebrief, setShowDebrief] = useState(false);
  const [askDiagnosis, setAskDiagnosis] = useState(false);
  const [finishing, setFinishing] = useState(false);

  const branch = ctrl.branch && ctrl.branch.id === ctrl.activeBranchId ? ctrl.branch : null;
  const isFinished = branch?.finished ?? false;
  const canSeeResults = devMode || isFinished;
  const lastExchange = branch?.exchanges.at(-1) ?? null;
  const unplayed = lastExchange?.playback === "partial" ? lastExchange : null;
  const replayExchange = branch?.exchanges.find((ex) => ex.id === replay.exchangeId) ?? null;
  const busy = voiceActive || Boolean(ctrl.pendingText);
  const walkedOut = lastExchange?.walked_out ? lastExchange : null;
  const feedback = useDebrief(branch?.id ?? null, branch?.head_exchange_id ?? null, canSeeResults && Boolean(branch?.exchanges.length));
  const coaching = canSeeResults ? feedback.debrief?.turns : undefined;

  useEffect(() => {
    if (!tabs.includes(tab)) setTab("transcript");
  }, [devMode]); // eslint-disable-line react-hooks/exhaustive-deps

  // Follow the newest answer, unless a jump from the score tree asked for a specific turn.
  useEffect(() => {
    if (branch && pendingJump && pendingJump.branchId === branch.id) {
      setSelectedId(pendingJump.exchangeId);
      setPendingJump(null);
      return;
    }
    setSelectedId(branch?.head_exchange_id ?? null);
  }, [branch?.id, branch?.head_exchange_id]); // eslint-disable-line react-hooks/exhaustive-deps

  const jumpTo = (branchId: string, exchangeId: string) => {
    if (branchId === ctrl.activeBranchId) {
      setSelectedId(exchangeId);
      return;
    }
    setPendingJump({ branchId, exchangeId });
    ctrl.selectBranch(branchId);
  };

  const finish = async (diagnosis: string | null) => {
    setFinishing(true);
    const done = await ctrl.finish(diagnosis);
    setFinishing(false);
    if (!done) return;
    setAskDiagnosis(false);
    setTab("feedback");
    setShowDebrief(true);
  };
  /** Normal end: ask for the diagnosis first. After a walk-out there is nothing left to diagnose. */
  const requestFinish = () => (walkedOut ? void finish(null) : setAskDiagnosis(true));

  // Dialogs belong to one branch; switching branches closes them.
  useEffect(() => { setShowDebrief(false); setAskDiagnosis(false); }, [ctrl.activeBranchId]);

  const selected = branch?.exchanges.find((e) => e.id === selectedId) ?? null;
  const showScores = (branchId: string) => devMode || ctrl.session.branches.some((b) => b.id === branchId && b.finished);
  const treeKey = ctrl.session.branches.map((b) => `${b.id}:${b.head_exchange_id}`).join("|");
  const [trust, rapport] = moodAt(ctrl.session, branch?.exchanges ?? []);
  const panelKey = `${branch?.id}:${branch?.exchanges.at(-1)?.playback}`;
  const s = ctrl.session;

  return (
    <main className="workspace">
      <section className="consult" aria-label="Consultation">
        <header className="consult-bar">
          <div className="consult-patient">
            <strong>{s.patient_name}</strong>
            <span className="muted">{s.patient_age} · {s.setting}</span>
            {devMode && <span className="dev-tag">{s.case_title} · {s.persona_label}</span>}
          </div>
          <BranchTabs branches={s.branches} activeId={ctrl.activeBranchId} onSelect={ctrl.selectBranch} disabled={busy} />
          <div className="consult-actions">
            {devMode && (
              <div className="header-meters">
                <Meter label="Trust" value={trust} />
                <Meter label="Rapport" value={rapport} />
              </div>
            )}
            {!isFinished && (branch?.exchanges.length ?? 0) > 0 && (
              <button className="primary small-btn" disabled={busy || askDiagnosis} onClick={requestFinish}>Finish consultation</button>
            )}
          </div>
        </header>
        {ctrl.error && (
          <div className="banner error" onClick={ctrl.clearError}>
            {ctrl.error} <span className="small">(click to dismiss)</span>
          </div>
        )}
        {branch && (
          <VoiceConversation
            key={branch.id}
            patientName={s.patient_name}
            caseId={s.case_id}
            replaying={replayExchange !== null}
            replayAudio={replay.audio}
            pending={unplayed}
            captionExchange={replayExchange ?? lastExchange}
            textPending={ctrl.pendingText}
            onSend={ctrl.sendVoice}
            onComplete={ctrl.completePlayback}
            onActiveChange={setVoiceActive}
            ended={walkedOut !== null}
            finished={isFinished}
            overlay={askDiagnosis && !isFinished ? (
              <DiagnosisDialog patientName={s.patient_name} busy={finishing}
                onSubmit={(dx) => void finish(dx)} onCancel={() => setAskDiagnosis(false)} />
            ) : showDebrief && isFinished ? (
              <DebriefCard debrief={feedback.debrief} error={feedback.error}
                onOpenFeedback={() => { setTab("feedback"); setShowDebrief(false); }}
                onClose={() => setShowDebrief(false)} />
            ) : null}
            endScreen={walkedOut && (
              <WalkOutScreen patientName={s.patient_name} retryTurn={walkedOut.parent_id ? walkedOut.turn_number - 1 : null}
                finished={isFinished} disabled={busy}
                onRetry={() => walkedOut.parent_id && void ctrl.fork(walkedOut.parent_id)} onResults={requestFinish} />
            )}
            composer={
              <TextComposer
                disabled={voiceActive || unplayed !== null || walkedOut !== null || isFinished}
                disabledHint={isFinished ? "Consultation finished. Use “Try a different question” in the transcript to retry from any turn." :
                  walkedOut ? `${s.patient_name} has left the consultation` : voiceActive ? "End voice to type instead" : "Listen to the last answer first"}
                pendingText={ctrl.pendingText}
                onSend={ctrl.send}
              />
            }
          />
        )}
      </section>

      <aside className="notes" aria-label="Consultation notes">
        <NotesTabs tabs={tabs} labels={TAB_LABELS} active={tab} label="Consultation notes" onChange={setTab} />
        <div className="notes-panel transcript-panel" role="tabpanel" id={panelId("transcript")}
          aria-labelledby={tabId("transcript")} hidden={tab !== "transcript"}>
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
            onPlayback={replay.onPlayback}
            disabled={voiceActive}
            showComposer={false}
            coaching={coaching}
          />
        </div>
        {tab !== "transcript" && (
          <div className="notes-panel" role="tabpanel" id={panelId(tab)} aria-labelledby={tabId(tab)}>
            <div className="panel">
              {tab === "god" && branch && (
                <GodViewPanel key={panelKey} sessionId={s.id} branchId={branch.id} headId={branch.head_exchange_id} onJump={setSelectedId} />
              )}
              {tab === "debug" && <DebugPanel exchange={selected} />}
              {tab === "feedback" && canSeeResults && (
                <FeedbackPanel debrief={feedback.debrief} error={feedback.error}
                  onJump={(id) => { setSelectedId(id); setTab("transcript"); }} />
              )}
              {RESULT_TABS.includes(tab) && !canSeeResults && (
                <LockedResults hasTurns={(branch?.exchanges.length ?? 0) > 0} onFinish={requestFinish} disabled={busy} />
              )}
              {tab === "score" && canSeeResults && branch && (
                <>
                  <ScorePanel key={panelKey} branchId={branch.id} headId={branch.head_exchange_id} onJump={setSelectedId} />
                  <ScoreTreePanel sessionId={s.id} refreshKey={treeKey} activeBranchId={ctrl.activeBranchId}
                    showScores={showScores} onJump={jumpTo} />
                </>
              )}
              {tab === "history" && canSeeResults && branch && (
                <HistoryPanel key={panelKey} branchId={branch.id} headId={branch.head_exchange_id} onJump={setSelectedId} />
              )}
              {tab === "compare" && (
                <>
                  {s.branches.length > 1 && (
                    <ScoreTreePanel sessionId={s.id} refreshKey={treeKey} activeBranchId={ctrl.activeBranchId}
                      showScores={showScores} onJump={jumpTo} />
                  )}
                  <ComparePanel key={panelKey} sessionId={s.id} branches={s.branches}
                    activeBranchId={ctrl.activeBranchId} showScores={showScores} />
                </>
              )}
            </div>
          </div>
        )}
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

interface WalkOutProps {
  patientName: string;
  /** Turn to retry from (the one before the walk-out), or null if it happened on the first turn. */
  retryTurn: number | null;
  finished: boolean;
  disabled: boolean;
  onRetry: () => void;
  onResults: () => void;
}

/** Game over: the patient left the room. Retry from the turn before, or review the attempt. */
function WalkOutScreen({ patientName, retryTurn, finished, disabled, onRetry, onResults }: WalkOutProps) {
  return (
    <div className="walkout" role="alertdialog" aria-labelledby="walkout-title" aria-describedby="walkout-text">
      <div className="walkout-card">
        <p className="walkout-kicker">Consultation ended</p>
        <h2 id="walkout-title">{patientName} walked out</h2>
        <p id="walkout-text">Trust and rapport fell too low, so the patient left before the history was complete.</p>
        <div className="walkout-actions">
          {retryTurn !== null && (
            <button type="button" className="primary" disabled={disabled} onClick={onRetry}>
              Try again from turn {retryTurn}
            </button>
          )}
          {!finished && <button type="button" className="secondary" disabled={disabled} onClick={onResults}>See results</button>}
        </div>
      </div>
    </div>
  );
}

import { useEffect, useId, useRef, useState, type CSSProperties, type KeyboardEvent } from "react";
import { resolveAvatar } from "../avatar/models";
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
  god: "Case overview",
  debug: "Why?",
  score: "Score",
  history: "History",
  compare: "Compare",
};
const COACHING_TABS: readonly Tab[] = ["transcript", "feedback", "god", "debug", "score", "history", "compare"];
const COMPACT_WORKSPACE = "(max-width: 900px)";
const MIN_NOTES_WIDTH = 320;
const MAX_NOTES_WIDTH = 680;
const RESIZE_STEP = 24;

interface Props {
  initial: SessionView;
  /** Branch to open first, e.g. when continuing a consultation from the chat history. */
  initialBranchId?: string;
  coachingMode: boolean;
  onReviewChange: (reviewing: boolean) => void;
  onReturnToStart: () => void;
}

function moodAt(session: SessionView, exchanges: ExchangeView[]): [number, number] {
  const rel = [...exchanges].reverse().find((e) => e.debug.relationship)?.debug.relationship;
  return rel ? [rel.trust_after, rel.rapport_after] : [session.initial_trust, session.initial_rapport];
}

export default function Workspace({ initial, initialBranchId, coachingMode, onReviewChange, onReturnToStart }: Props) {
  const ctrl = useSession(initial, initialBranchId);
  const replay = useReplayAudio();
  const [tab, setTab] = useState<Tab>("transcript");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [pendingJump, setPendingJump] = useState<{ branchId: string; exchangeId: string } | null>(null);
  const [voiceActive, setVoiceActive] = useState(false);
  const [showDebrief, setShowDebrief] = useState(false);
  const [askDiagnosis, setAskDiagnosis] = useState(false);
  const [finishing, setFinishing] = useState(false);
  const [notesOpen, setNotesOpen] = useState(() => !window.matchMedia(COMPACT_WORKSPACE).matches);
  const [notesWidth, setNotesWidth] = useState<number | null>(null);
  const [workspaceWidth, setWorkspaceWidth] = useState(window.innerWidth);
  const notesId = useId();
  const workspaceRef = useRef<HTMLElement>(null);
  const notesToggle = useRef<HTMLButtonElement>(null);
  const compactClose = useRef<HTMLButtonElement>(null);
  const drag = useRef<{ x: number; width: number } | null>(null);
  const notesMax = Math.max(MIN_NOTES_WIDTH, Math.min(MAX_NOTES_WIDTH, Math.round(workspaceWidth * .55)));
  const clampWidth = (width: number) => Math.max(MIN_NOTES_WIDTH, Math.min(notesMax, Math.round(width)));
  const visibleNotesWidth = clampWidth(notesWidth ?? Math.min(440, workspaceWidth * .3));

  useEffect(() => {
    const workspace = workspaceRef.current;
    if (!workspace) return;
    const observer = new ResizeObserver(([entry]) => setWorkspaceWidth(entry.contentRect.width));
    observer.observe(workspace);
    return () => observer.disconnect();
  }, []);

  const openNotes = () => {
    setNotesOpen(true);
    if (window.matchMedia(COMPACT_WORKSPACE).matches) {
      requestAnimationFrame(() => {
        compactClose.current?.focus({ preventScroll: true });
        compactClose.current?.scrollIntoView({ block: "start" });
      });
    }
  };

  const closeNotes = () => {
    setNotesOpen(false);
    notesToggle.current?.focus();
  };

  const resizeFromKeyboard = (event: KeyboardEvent<HTMLDivElement>) => {
    switch (event.key) {
      case "ArrowLeft": setNotesWidth(clampWidth(visibleNotesWidth + RESIZE_STEP)); break;
      case "ArrowRight": setNotesWidth(clampWidth(visibleNotesWidth - RESIZE_STEP)); break;
      case "Home": setNotesWidth(MIN_NOTES_WIDTH); break;
      case "End": setNotesWidth(notesMax); break;
      case "Enter": closeNotes(); break;
      default: return;
    }
    event.preventDefault();
  };

  const branch = ctrl.branch && ctrl.branch.id === ctrl.activeBranchId ? ctrl.branch : null;
  const isFinished = branch?.finished ?? false;
  const lastExchange = branch?.exchanges.at(-1) ?? null;
  const unplayed = lastExchange?.playback === "partial" ? lastExchange : null;
  const revealedReply = unplayed ? branch?.exchanges.at(-2) ?? null : lastExchange;
  const replayExchange = coachingMode ? branch?.exchanges.find((ex) => ex.id === replay.exchangeId) ?? null : null;
  const busy = voiceActive || Boolean(ctrl.pendingText);
  const walkedOut = lastExchange?.walked_out ? lastExchange : null;
  const feedbackRevision = `${lastExchange?.id}:${lastExchange?.playback}:${isFinished}`;
  const feedback = useDebrief(branch?.id ?? null, feedbackRevision, (coachingMode || isFinished) && Boolean(lastExchange));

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
  const fork = async (exchangeId: string) => {
    if (await ctrl.fork(exchangeId)) onReviewChange(false);
  };

  // Dialogs belong to one branch; switching branches closes them.
  useEffect(() => { setShowDebrief(false); setAskDiagnosis(false); }, [ctrl.activeBranchId]);

  const selected = branch?.exchanges.find((e) => e.id === selectedId) ?? null;
  const showScores = (branchId: string) => coachingMode || ctrl.session.branches.some((b) => b.id === branchId && b.finished);
  const treeKey = ctrl.session.branches.map((b) => `${b.id}:${b.head_exchange_id}`).join("|");
  const [trust, rapport] = moodAt(ctrl.session, branch?.exchanges ?? []);
  const panelKey = `${branch?.id}:${branch?.exchanges.at(-1)?.playback}`;
  const s = ctrl.session;

  return (
    <main ref={workspaceRef} className={`workspace${coachingMode && notesOpen ? " notes-open" : ""}`}
      style={{ "--notes-width": `${visibleNotesWidth}px` } as CSSProperties}>
      <section className="consult" aria-label="Consultation">
        {coachingMode ? <header className="consult-bar">
          <div className="consult-patient">
            <h1>{s.patient_name}</h1>
            <span className="muted">{s.patient_age} years · {s.setting}</span>
            <span className="coaching-context">{s.case_title} · {s.persona_label}</span>
          </div>
          <div className="consult-actions">
            <div className="header-meters">
              <Meter label="Trust" value={trust} />
              <Meter label="Rapport" value={rapport} />
            </div>
            {!isFinished && (branch?.exchanges.length ?? 0) > 0 && (
              <button className="primary small-btn" disabled={busy || Boolean(unplayed) || finishing || askDiagnosis} onClick={requestFinish}>Finish consultation</button>
            )}
            <button ref={notesToggle} type="button" className="notes-toggle"
              aria-expanded={notesOpen} aria-controls={notesId} onClick={notesOpen ? closeNotes : openNotes}>
              <svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
                <rect x="2.5" y="3.5" width="15" height="13" rx="2" />
                <path d="M12.5 3.5v13" />
              </svg>
              {notesOpen ? "Hide notes" : "Show notes"}
            </button>
          </div>
          <BranchTabs branches={s.branches} activeId={ctrl.activeBranchId} onSelect={ctrl.selectBranch} disabled={busy} />
        </header> : <h1 className="visually-hidden">Consultation with {s.patient_name}</h1>}
        {ctrl.error && !askDiagnosis && (
          <div className="banner error" onClick={ctrl.clearError}>
            {ctrl.error} <span className="small">(click to dismiss)</span>
          </div>
        )}
        {branch && (
          <VoiceConversation
            key={branch.id}
            patientName={s.patient_name}
            avatar={resolveAvatar(s)}
            immersive={!coachingMode}
            replay={replayExchange && replay.audio ? { exchange: replayExchange, audio: replay.audio } : null}
            pending={unplayed}
            revealedReply={revealedReply}
            textPending={ctrl.pendingText}
            onSend={ctrl.sendVoice}
            onComplete={ctrl.completePlayback}
            onActiveChange={setVoiceActive}
            onDiagnose={!coachingMode && lastExchange && !walkedOut && !isFinished && !unplayed ? requestFinish : undefined}
            ended={walkedOut !== null}
            finished={isFinished}
            overlay={askDiagnosis && !isFinished ? (
              <DiagnosisDialog patientName={s.patient_name} busy={finishing} allowSkip={coachingMode} error={ctrl.error}
                onSubmit={(dx) => void finish(dx)} onCancel={() => setAskDiagnosis(false)} />
            ) : (showDebrief || !coachingMode) && isFinished ? (
              <DebriefCard debrief={feedback.debrief} error={feedback.error}
                onOpenFeedback={() => { if (!coachingMode) onReviewChange(true); setTab("feedback"); setShowDebrief(false); openNotes(); }}
                onReturnToStart={onReturnToStart} />
            ) : null}
            endScreen={walkedOut && (coachingMode ? (
              <WalkOutScreen patientName={s.patient_name} retryTurn={walkedOut.parent_id ? walkedOut.turn_number - 1 : null}
                finished={isFinished} disabled={busy}
                onRetry={() => walkedOut.parent_id && void fork(walkedOut.parent_id)} onResults={requestFinish} />
            ) : <div className="scene-status" role="status">The patient has left.
              <button type="button" className="ghost" disabled={finishing || busy} onClick={requestFinish}>See results</button>
            </div>)}
            composer={
              <TextComposer
                disabled={voiceActive || unplayed !== null || walkedOut !== null || isFinished}
                disabledHint={!coachingMode ? (isFinished || walkedOut ? "Consultation ended" : undefined) :
                  isFinished ? "Consultation finished. Use “Try a different question” in the transcript to retry from any turn." :
                  walkedOut ? `${s.patient_name} has left the consultation` : voiceActive ? "End voice to type instead" : "Listen to the last answer first"}
                pendingText={ctrl.pendingText}
                onSend={ctrl.send}
              />
            }
          />
        )}
      </section>

      {coachingMode && notesOpen && (
        <div className="notes-resize" role="separator" tabIndex={0} aria-label="Resize consultation notes"
          aria-controls={notesId} aria-orientation="vertical" aria-valuemin={MIN_NOTES_WIDTH}
          aria-valuemax={notesMax} aria-valuenow={visibleNotesWidth} aria-valuetext={`${visibleNotesWidth} pixels`}
          title="Drag to resize · Arrow keys to adjust" onKeyDown={resizeFromKeyboard}
          onPointerDown={(event) => {
            if (event.button !== 0 || !event.isPrimary) return;
            event.currentTarget.focus();
            event.currentTarget.setPointerCapture(event.pointerId);
            drag.current = { x: event.clientX, width: visibleNotesWidth };
          }}
          onPointerMove={(event) => {
            if (!drag.current || !event.currentTarget.hasPointerCapture(event.pointerId)) return;
            setNotesWidth(clampWidth(drag.current.width + drag.current.x - event.clientX));
          }}
          onLostPointerCapture={() => { drag.current = null; }}>
          <span aria-hidden="true" />
        </div>
      )}
      {coachingMode && <aside id={notesId} className="notes" aria-label="Consultation notes" hidden={!notesOpen}
        onKeyDown={(event) => {
          if (event.key === "Escape" && !event.defaultPrevented) closeNotes();
        }}>
        <div className="notes-compact-header">
          <strong>Consultation notes</strong>
          <button ref={compactClose} type="button" className="notes-toggle" onClick={closeNotes}>Hide notes</button>
        </div>
        <NotesTabs tabs={COACHING_TABS} labels={TAB_LABELS} active={tab} label="Consultation notes" onChange={setTab} />
        <div className="notes-panel transcript-panel" role="tabpanel" id={panelId("transcript")}
          aria-labelledby={tabId("transcript")} hidden={tab !== "transcript"}>
          <ChatView
            key={ctrl.activeBranchId}
            branch={branch}
            coachingMode
            pendingText={ctrl.pendingText}
            selectedId={selectedId}
            onSelect={setSelectedId}
            onFork={fork}
            onSend={ctrl.send}
            onReveal={ctrl.completePlayback}
            onPlayback={replay.onPlayback}
            disabled={voiceActive}
            showComposer={false}
            coaching={feedback.debrief?.turns}
          />
        </div>
        {tab !== "transcript" && (
          <div className="notes-panel" role="tabpanel" id={panelId(tab)} aria-labelledby={tabId(tab)}>
            <div className="panel">
              {tab === "god" && branch && (
                <GodViewPanel key={panelKey} sessionId={s.id} branchId={branch.id} headId={branch.head_exchange_id} onJump={setSelectedId} />
              )}
              {tab === "debug" && <DebugPanel exchange={selected} />}
              {tab === "feedback" && (
                <FeedbackPanel debrief={feedback.debrief} error={feedback.error}
                  onJump={(id) => { setSelectedId(id); setTab("transcript"); }} />
              )}
              {tab === "score" && branch && (
                <>
                  <ScorePanel key={panelKey} branchId={branch.id} headId={branch.head_exchange_id} onJump={setSelectedId} />
                  <ScoreTreePanel sessionId={s.id} refreshKey={treeKey} activeBranchId={ctrl.activeBranchId}
                    showScores={showScores} onJump={jumpTo} />
                </>
              )}
              {tab === "history" && branch && (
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
      </aside>}
    </main>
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

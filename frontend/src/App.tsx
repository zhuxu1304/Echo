import { useEffect, useState } from "react";
import { api, errorText } from "./api";
import SettingsMenu from "./components/SettingsMenu";
import StartScreen from "./components/StartScreen";
import Workspace from "./components/Workspace";
import { useCoachingMode } from "./hooks/useCoachingMode";
import type { SessionOverrides, SessionSummary, SessionView } from "./types";

export default function App() {
  const [coachingMode, setCoachingMode] = useCoachingMode();
  const [llmMode, setLlmMode] = useState<string>("");
  const [adminEnabled, setAdminEnabled] = useState(false);
  // Bumped when an admin adds a case, so case pickers fetch the list again.
  const [casesRevision, setCasesRevision] = useState(0);
  const [session, setSession] = useState<SessionView | null>(null);
  const [branchId, setBranchId] = useState<string | undefined>(undefined);
  const [reviewing, setReviewing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);

  useEffect(() => {
    api
      .health()
      .then((h) => {
        setLlmMode(h.llm_mode);
        setAdminEnabled(h.dev_mode_allowed === true);
      })
      .catch((err) => setError(errorText(err)));
  }, []);

  const load = async (task: () => Promise<{ session: SessionView; branchId?: string }>, review = false) => {
    setStarting(true);
    setError(null);
    try {
      const next = await task();
      setBranchId(next.branchId);
      setReviewing(review);
      setSession(next.session);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setStarting(false);
    }
  };

  const start = (overrides: SessionOverrides) =>
    load(async () => ({ session: await api.createSession(overrides) }));

  /** Continue (or review) a consultation from the chat history. */
  const open = (item: SessionSummary) =>
    load(async () => ({
      session: await api.getSession(item.id),
      branchId: item.resume_branch_id ?? item.review_branch_id,
    }), item.status === "ended");

  /** An ended consultation: fork a new attempt from the given turn and open it. */
  const retry = (sessionId: string, exchangeId: string) =>
    load(async () => {
      const session = await api.getSession(sessionId);
      const branch = await api.fork(sessionId, exchangeId);
      return { session: { ...session, branches: [...session.branches, branch] }, branchId: branch.id };
    });

  const showCoaching = coachingMode || Boolean(session && reviewing);
  const goHome = () => setSession(null);

  return (
    <div className="app">
      <header className="topbar">
        <button type="button" className="brand" onClick={goHome} disabled={starting} aria-label="echo home">
          <img className="logo" src="/assets/echo-mark.png" width={32} height={32} alt="" />
          echo
        </button>
        <div className="topbar-right">
          {showCoaching && <span className="badge">{reviewing && session ? "Review" : "Coaching Mode"}</span>}
          {showCoaching && llmMode && <span className={`badge mode-${llmMode}`}>LLM: {llmMode}</span>}
          {session && (
            <button type="button" className="ghost" onClick={goHome} disabled={starting}>
              Consultations
            </button>
          )}
          <SettingsMenu coachingMode={showCoaching} onCoachingModeChange={(value) => { setReviewing(false); setCoachingMode(value); }}
            adminEnabled={adminEnabled} onCaseAdded={() => setCasesRevision((n) => n + 1)}
            onStartCase={(caseId) => void start({ case_id: caseId })} />
        </div>
      </header>
      {error && <div className="banner error">{error}</div>}
      {session ? (
        <Workspace key={`${session.id}:${branchId ?? ""}`} initial={session} initialBranchId={branchId}
          coachingMode={showCoaching} onReviewChange={setReviewing} onReturnToStart={goHome} />
      ) : (
        <StartScreen casesRevision={casesRevision} coachingMode={coachingMode} starting={starting} onStart={start} onOpen={open} onRetry={retry} />
      )}
    </div>
  );
}

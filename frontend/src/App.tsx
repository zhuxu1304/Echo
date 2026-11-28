import { useEffect, useState } from "react";
import { api, errorText } from "./api";
import SettingsMenu from "./components/SettingsMenu";
import StartScreen from "./components/StartScreen";
import Workspace from "./components/Workspace";
import { useDevMode } from "./hooks/useDevMode";
import type { SessionOverrides, SessionView } from "./types";

export default function App() {
  const [devMode, setDevMode] = useDevMode();
  const [llmMode, setLlmMode] = useState<string>("");
  const [session, setSession] = useState<SessionView | null>(null);
  const [branchId, setBranchId] = useState<string | undefined>(undefined);
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);

  useEffect(() => {
    api
      .health()
      .then((h) => setLlmMode(h.llm_mode))
      .catch((err) => setError(errorText(err)));
  }, []);

  const load = async (task: () => Promise<{ session: SessionView; branchId?: string }>) => {
    setStarting(true);
    setError(null);
    try {
      const next = await task();
      setBranchId(next.branchId);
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
  const open = (sessionId: string, resumeBranchId?: string) =>
    load(async () => ({ session: await api.getSession(sessionId), branchId: resumeBranchId }));

  /** An ended consultation: fork a new attempt from the given turn and open it. */
  const retry = (sessionId: string, exchangeId: string) =>
    load(async () => {
      const branch = await api.fork(sessionId, exchangeId);
      return { session: await api.getSession(sessionId), branchId: branch.id };
    });

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="logo">♥</span> MoodPatient
          <span className="subtitle">Virtual Interview Patient</span>
        </div>
        <div className="topbar-right">
          {devMode && <span className="badge dev">Developer mode</span>}
          {devMode && llmMode && <span className={`badge mode-${llmMode}`}>LLM: {llmMode}</span>}
          {session && (
            <button className="ghost" onClick={() => setSession(null)}>
              New patient / history
            </button>
          )}
          <SettingsMenu devMode={devMode} onDevModeChange={setDevMode} />
        </div>
      </header>
      {error && <div className="banner error">{error}</div>}
      {session ? (
        <Workspace key={`${session.id}:${branchId ?? ""}`} initial={session} initialBranchId={branchId} devMode={devMode} />
      ) : (
        <StartScreen devMode={devMode} starting={starting} onStart={start} onOpen={open} onRetry={retry} />
      )}
    </div>
  );
}

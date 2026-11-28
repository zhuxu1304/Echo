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
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);

  useEffect(() => {
    api
      .health()
      .then((h) => setLlmMode(h.llm_mode))
      .catch((err) => setError(errorText(err)));
  }, []);

  const start = async (overrides: SessionOverrides) => {
    setStarting(true);
    setError(null);
    try {
      setSession(await api.createSession(overrides));
    } catch (err) {
      setError(errorText(err));
    } finally {
      setStarting(false);
    }
  };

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
              New patient
            </button>
          )}
          <SettingsMenu devMode={devMode} onDevModeChange={setDevMode} />
        </div>
      </header>
      {error && <div className="banner error">{error}</div>}
      {session ? (
        <Workspace key={session.id} initial={session} devMode={devMode} />
      ) : (
        <StartScreen devMode={devMode} starting={starting} onStart={start} />
      )}
    </div>
  );
}

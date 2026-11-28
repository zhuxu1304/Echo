import { useEffect, useState } from "react";
import { api, errorText } from "../api";
import type { DevOptions, SessionOverrides } from "../types";
import ChatHistory from "./ChatHistory";

interface Props {
  devMode: boolean;
  starting: boolean;
  onStart: (overrides: SessionOverrides) => void;
  onOpen: (sessionId: string, branchId?: string) => void;
  onRetry: (sessionId: string, exchangeId: string) => void;
}

const RANDOM = "";

export default function StartScreen({ devMode, starting, onStart, onOpen, onRetry }: Props) {
  return (
    <main className="start">
      <section className="case-card">
        <div className="start-kicker"><span /> A QUIETER SPACE TO PRACTICE</div>
        <h1>Good care starts<br /><em>with listening.</em></h1>
        <p className="start-intro">Meet a virtual patient and practice taking a thoughtful history, one conversation at a time.</p>
        <div className="start-details"><div><span>01</span><strong>Meet your patient</strong><small>A new case and personality each time.</small></div><div><span>02</span><strong>Have a conversation</strong><small>Speak naturally or write at your own pace.</small></div><div><span>03</span><strong>Reflect and grow</strong><small>Review your history and communication.</small></div></div>
        <button className="primary" disabled={starting} onClick={() => onStart({})}>
          {starting ? "Calling the patient in…" : <>Start consultation <span aria-hidden="true">↗</span></>}
        </button>
        <p className="start-footnote">A safe space to practice. Your patient is AI-generated.</p>
        <ChatHistory devMode={devMode} busy={starting} onOpen={onOpen} onRetry={onRetry} />
        {devMode && <DevStartOptions starting={starting} onStart={onStart} />}
      </section>
    </main>
  );
}

function DevStartOptions({ starting, onStart }: Pick<Props, "starting" | "onStart">) {
  const [options, setOptions] = useState<DevOptions | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [caseId, setCaseId] = useState(RANDOM);
  const [personaId, setPersonaId] = useState(RANDOM);
  const [trust, setTrust] = useState("");
  const [rapport, setRapport] = useState("");

  useEffect(() => {
    api.devOptions().then(setOptions).catch((err) => setError(errorText(err)));
  }, []);

  const parse = (value: string): number | undefined => {
    if (value.trim() === "") return undefined;
    const n = Number(value);
    return Number.isInteger(n) && n >= 0 && n <= 100 ? n : undefined;
  };

  const start = () =>
    onStart({
      case_id: caseId || undefined,
      persona_id: personaId || undefined,
      initial_trust: parse(trust),
      initial_rapport: parse(rapport),
    });

  if (error) return <p className="warn-text">{error}</p>;
  if (!options) return null;
  return (
    <div className="dev-start">
      <h2>Developer: choose instead of random</h2>
      <div className="dev-grid">
        <label>
          Case
          <select value={caseId} onChange={(e) => setCaseId(e.target.value)}>
            <option value={RANDOM}>Random</option>
            {options.cases.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
          </select>
        </label>
        <label>
          Persona
          <select value={personaId} onChange={(e) => setPersonaId(e.target.value)}>
            <option value={RANDOM}>Random</option>
            {options.personas.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
          </select>
        </label>
        <label>
          Initial trust (0–100)
          <input inputMode="numeric" placeholder="Random" value={trust} onChange={(e) => setTrust(e.target.value)} />
        </label>
        <label>
          Initial rapport (0–100)
          <input inputMode="numeric" placeholder="Random" value={rapport} onChange={(e) => setRapport(e.target.value)} />
        </label>
      </div>
      <button className="ghost" disabled={starting} onClick={start}>Start with these settings</button>
    </div>
  );
}

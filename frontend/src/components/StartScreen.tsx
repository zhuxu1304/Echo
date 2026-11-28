import { useEffect, useState } from "react";
import { api, errorText } from "../api";
import type { DevOptions, SessionOverrides, SessionSummary } from "../types";
import ChatHistory from "./ChatHistory";

interface Props {
  /** Changes when the case list changes (an admin added a case). */
  casesRevision: number;
  coachingMode: boolean;
  starting: boolean;
  onStart: (overrides: SessionOverrides) => void;
  onOpen: (item: SessionSummary) => void;
  onRetry: (sessionId: string, exchangeId: string) => void;
}

const RANDOM = "";

export default function StartScreen({ casesRevision, coachingMode, starting, onStart, onOpen, onRetry }: Props) {
  return (
    <main className="start">
      <section className="case-card" aria-labelledby="practice-title">
        <div className="start-overview">
          <div className="start-copy">
            <h1 id="practice-title">Practice a consultation</h1>
            <p>Take a patient history by voice or text, then review feedback on your questions.</p>
            <button type="button" className="primary" disabled={starting} onClick={() => onStart({})}>
              {starting ? "Starting consultation…" : "Start consultation"}
            </button>
            <p className="start-disclosure">Patients are AI-generated. Voice audio is not saved.</p>
          </div>
          <img className="start-room" src="/assets/consultation-room.webp" alt="" width={1672} height={941} />
        </div>
        <ChatHistory coachingMode={coachingMode} busy={starting} onOpen={onOpen} onRetry={onRetry} />
        {coachingMode && <DevStartOptions key={casesRevision} starting={starting} onStart={onStart} />}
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
      <h2>Choose a practice case</h2>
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

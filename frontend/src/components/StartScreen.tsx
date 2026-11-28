import { useEffect, useState } from "react";
import { api, errorText } from "../api";
import type { DevOptions, SessionOverrides } from "../types";

interface Props {
  devMode: boolean;
  starting: boolean;
  onStart: (overrides: SessionOverrides) => void;
}

const RANDOM = "";

export default function StartScreen({ devMode, starting, onStart }: Props) {
  return (
    <main className="start">
      <section className="case-card">
        <h1>History-taking practice</h1>
        <p>
          A patient is waiting. You won't know their complaint or personality in advance —
          both are chosen at random, like on a real ward. Take a history in English; the patient
          only reveals what you ask for, and opens up more when they trust you.
        </p>
        <p className="muted">
          When you finish, you get a score and a structured history. You can go back to any answer,
          try a different question and compare what each path uncovered.
        </p>
        <button className="primary" disabled={starting} onClick={() => onStart({})}>
          {starting ? "Calling the patient in…" : "Start consultation"}
        </button>
        {devMode && <DevStartOptions starting={starting} onStart={onStart} />}
      </section>
    </main>
  );
}

function DevStartOptions({ starting, onStart }: Omit<Props, "devMode">) {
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

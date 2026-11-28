import { useEffect, useRef, useState, type FormEvent } from "react";

const MAX_LENGTH = 200;

interface Props {
  patientName: string;
  busy: boolean;
  onSubmit: (diagnosis: string | null) => void;
  onCancel: () => void;
}

/** Ends the consultation: the student commits to one working diagnosis, which is then graded. */
export default function DiagnosisDialog({ patientName, busy, onSubmit, onCancel }: Props) {
  const [text, setText] = useState("");
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => input.current?.focus(), []);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!busy && text.trim()) onSubmit(text.trim());
  };

  return (
    <div className="debrief-overlay" role="dialog" aria-modal="true" aria-labelledby="dx-title"
      onKeyDown={(e) => { if (e.key === "Escape" && !busy) onCancel(); }}>
      <form className="debrief-card dx-card" onSubmit={submit}>
        <p className="walkout-kicker debrief-kicker">Finish the consultation</p>
        <h2 id="dx-title">What is your working diagnosis?</h2>
        <p className="debrief-summary">
          Name the one condition that best explains {patientName}'s story. Your result combines this diagnosis (30%)
          with how well you took the history and communicated (70%). After submitting, the conversation is locked.
        </p>
        <label className="visually-hidden" htmlFor="dx-input">Working diagnosis</label>
        <input id="dx-input" ref={input} className="dx-input" value={text} maxLength={MAX_LENGTH} autoComplete="off"
          placeholder="e.g. the specific condition, as you would write it in the notes" onChange={(e) => setText(e.target.value)} />
        <div className="walkout-actions">
          <button type="submit" className="primary" disabled={busy || !text.trim()}>Submit diagnosis</button>
          <button type="button" className="secondary" disabled={busy} onClick={() => onSubmit(null)}>Finish without a diagnosis</button>
          <button type="button" className="link" disabled={busy} onClick={onCancel}>Keep asking</button>
        </div>
      </form>
    </div>
  );
}

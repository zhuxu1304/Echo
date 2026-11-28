import { useEffect, useId, useRef, useState } from "react";
import AddCaseDialog from "./AddCaseDialog";

interface Props {
  coachingMode: boolean;
  onCoachingModeChange: (value: boolean) => void;
  /** The server allows admin tools (DEV_MODE_ALLOWED). */
  adminEnabled: boolean;
  onCaseAdded: (caseId: string) => void;
  onStartCase: (caseId: string) => void;
}

export default function SettingsMenu({ coachingMode, onCoachingModeChange, adminEnabled, onCaseAdded, onStartCase }: Props) {
  const [open, setOpen] = useState(false);
  const [addingCase, setAddingCase] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const settingsId = useId();

  useEffect(() => {
    if (!open) return;
    const close = (event: MouseEvent) => {
      if (ref.current && !ref.current.contains(event.target as Node)) setOpen(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        if (ref.current?.contains(document.activeElement)) trigger.current?.focus();
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div className="settings" ref={ref}>
      <button ref={trigger} type="button" className="ghost" aria-expanded={open}
        aria-controls={open ? settingsId : undefined} onClick={() => setOpen((v) => !v)}>
        ⚙ Settings
      </button>
      {open && (
        <div id={settingsId} className="settings-popover">
          <fieldset className="practice-modes">
            <legend>Practice mode</legend>
            <label className="toggle">
              <input type="radio" name="practice-mode" checked={!coachingMode} onChange={() => onCoachingModeChange(false)} />
              <span><strong>Immersive Mode</strong><span className="muted small">Take the history independently. Submit your diagnosis to see feedback.</span></span>
            </label>
            <label className="toggle">
              <input type="radio" name="practice-mode" checked={coachingMode} onChange={() => onCoachingModeChange(true)} />
              <span><strong>Coaching Mode</strong><span className="muted small">See feedback as you go, plus the full case and score.</span></span>
            </label>
          </fieldset>
          {adminEnabled && (
            <section className="settings-admin" aria-label="Admin">
              <h3>Admin</h3>
              <button type="button" className="ghost small-btn" onClick={() => { setOpen(false); setAddingCase(true); }}>
                + Add case…
              </button>
              <span className="muted small">Upload a case YAML for this server run.</span>
            </section>
          )}
        </div>
      )}
      {addingCase && (
        <AddCaseDialog onClose={() => setAddingCase(false)} onAdded={onCaseAdded}
          onStartCase={(caseId) => { setAddingCase(false); onStartCase(caseId); }} />
      )}
    </div>
  );
}

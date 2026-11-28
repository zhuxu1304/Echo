import { useEffect, useRef, useState } from "react";

interface Props {
  devMode: boolean;
  onDevModeChange: (value: boolean) => void;
}

export default function SettingsMenu({ devMode, onDevModeChange }: Props) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const close = (event: MouseEvent) => {
      if (ref.current && !ref.current.contains(event.target as Node)) setOpen(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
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
      <button className="ghost" aria-expanded={open} onClick={() => setOpen((v) => !v)}>
        ⚙ Settings
      </button>
      {open && (
        <div className="settings-popover" role="dialog" aria-label="Settings">
          <label className="toggle">
            <input
              type="checkbox"
              checked={devMode}
              onChange={(e) => onDevModeChange(e.target.checked)}
            />
            <span>
              <strong>Developer mode</strong>
              <span className="muted small">
                God view: diagnosis, persona, trust &amp; rapport, all facts, live score, and
                manual case/persona selection.
              </span>
            </span>
          </label>
        </div>
      )}
    </div>
  );
}

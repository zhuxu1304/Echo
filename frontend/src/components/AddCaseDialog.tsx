import { useEffect, useId, useRef, useState, type ChangeEvent } from "react";
import { api, CASE_TEMPLATE_URL, errorText } from "../api";
import { resolveAvatar } from "../avatar/models";
import type { CasePreview } from "../types";

const MAX_FILE_BYTES = 500 * 1024;

interface Props {
  onClose: () => void;
  /** The case was added on the server: refresh lists that show cases. */
  onAdded: (caseId: string) => void;
  onStartCase: (caseId: string) => void;
}

type Stage =
  | { kind: "empty" }
  | { kind: "checking"; fileName: string }
  | { kind: "invalid"; fileName: string; message: string }
  | { kind: "valid"; fileName: string; content: string; preview: CasePreview }
  | { kind: "adding"; fileName: string; content: string; preview: CasePreview }
  | { kind: "added"; preview: CasePreview };

function readFile(file: File): Promise<string> {
  if (file.size > MAX_FILE_BYTES) return Promise.reject(new Error("The file is larger than 500 KB."));
  return file.text();
}

/** Admin tool: upload a case YAML, check it, and add it until the server restarts. */
export default function AddCaseDialog({ onClose, onAdded, onStartCase }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const fileId = useId();
  const [stage, setStage] = useState<Stage>({ kind: "empty" });
  const busy = stage.kind === "checking" || stage.kind === "adding";

  useEffect(() => {
    const node = dialog.current!;
    node.showModal();
    return () => node.close();
  }, []);

  const check = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = ""; // choosing the same file again re-checks it
    if (!file) return;
    setStage({ kind: "checking", fileName: file.name });
    try {
      const content = await readFile(file);
      const preview = await api.uploadCase(content, true);
      setStage({ kind: "valid", fileName: file.name, content, preview });
    } catch (err) {
      setStage({ kind: "invalid", fileName: file.name, message: errorText(err) });
    }
  };

  const add = async () => {
    if (stage.kind !== "valid") return;
    setStage({ ...stage, kind: "adding" });
    try {
      const preview = await api.uploadCase(stage.content, false);
      setStage({ kind: "added", preview });
      onAdded(preview.id);
    } catch (err) {
      setStage({ kind: "invalid", fileName: stage.fileName, message: errorText(err) });
    }
  };

  return (
    <dialog ref={dialog} className="admin-dialog" aria-labelledby={titleId}
      onCancel={(e) => { e.preventDefault(); if (!busy) onClose(); }}>
      <p className="admin-kicker">Admin</p>
      <h2 id={titleId}>Add a case</h2>
      <p className="muted small">
        Upload a case file in the same YAML format as the built-in cases. It is checked first,
        then stays available until the server restarts. Nothing is saved to disk.
      </p>

      <ol className="admin-steps">
        <li>
          <a href={CASE_TEMPLATE_URL} download="case-template.yaml">Download the template</a>
          <span className="muted small"> (a built-in case with instructions)</span>
        </li>
        <li>
          <label htmlFor={fileId}>Choose your .yaml file</label>
          <input id={fileId} type="file" accept=".yaml,.yml,application/x-yaml,text/yaml"
            disabled={busy || stage.kind === "added"} onChange={check} />
        </li>
      </ol>

      <StageView stage={stage} />

      <div className="admin-actions">
        {(stage.kind === "valid" || stage.kind === "adding") && (
          <button type="button" className="primary" disabled={busy} onClick={add}>
            {stage.kind === "adding" ? "Adding…" : "Add case"}
          </button>
        )}
        {stage.kind === "added" && (
          <button type="button" className="primary" onClick={() => onStartCase(stage.preview.id)}>
            Start consultation with this case
          </button>
        )}
        <button type="button" className="ghost" disabled={busy} onClick={onClose}>
          {stage.kind === "added" ? "Done" : "Cancel"}
        </button>
      </div>
    </dialog>
  );
}

function StageView({ stage }: { stage: Stage }) {
  switch (stage.kind) {
    case "empty":
      return null;
    case "checking":
      return <p className="muted small" role="status">Checking {stage.fileName}…</p>;
    case "invalid":
      return (
        <div className="admin-error" role="alert">
          <strong>{stage.fileName} cannot be added</strong>
          <pre>{stage.message}</pre>
        </div>
      );
    default:
      return <CasePreviewCard preview={stage.preview} added={stage.kind === "added"} />;
  }
}

function CasePreviewCard({ preview, added }: { preview: CasePreview; added: boolean }) {
  const avatar = resolveAvatar(preview);
  return (
    <section className="admin-preview" aria-live="polite">
      <p className={added ? "admin-status ok" : "admin-status"}>
        {added ? "Added. It is now in the case list and the random draw." : "The file is valid. Check the summary, then add it."}
      </p>
      <h3>{preview.title} <span className="muted small">({preview.id})</span></h3>
      <p className="small">{preview.patient_name}, {preview.patient_age}, {preview.patient_sex} · {preview.setting}</p>
      <p className="small">{preview.summary}</p>
      <dl className="admin-facts">
        <div><dt>Diagnosis</dt><dd>{preview.working_diagnosis}</dd></div>
        <div><dt>Content</dt><dd>{preview.sections} sections · {preview.topics} topic groups · {preview.facts} facts · {preview.personas} personas</dd></div>
        <div><dt>Avatar</dt><dd>{avatar.name}{preview.patient_avatar ? "" : " (picked from sex and age)"}</dd></div>
      </dl>
    </section>
  );
}

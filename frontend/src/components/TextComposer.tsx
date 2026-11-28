import { useState, type FormEvent, type KeyboardEvent } from "react";

interface Props {
  disabled: boolean;
  /** Text of a question that is currently being answered (blocks sending). */
  pendingText: string | null;
  disabledHint?: string;
  onSend: (text: string) => Promise<boolean>;
}

const MAX_LENGTH = 1000;

/** Single-line-first text input for typed questions; Enter sends, Shift+Enter adds a line. */
export default function TextComposer({ disabled, pendingText, disabledHint, onSend }: Props) {
  const [draft, setDraft] = useState("");
  const tooLong = draft.length > MAX_LENGTH;
  const blocked = disabled || Boolean(pendingText);

  const submit = async (event?: FormEvent) => {
    event?.preventDefault();
    const text = draft.trim();
    if (!text || tooLong || blocked) return;
    setDraft("");
    const ok = await onSend(text);
    if (!ok) setDraft((current) => current || text);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void submit();
    }
  };

  return (
    <form className="text-composer" onSubmit={submit}>
      <label className="visually-hidden" htmlFor="question-input">Type a question for the patient</label>
      <textarea
        id="question-input"
        value={draft}
        rows={1}
        placeholder={disabled && disabledHint ? disabledHint : "Type a question"}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={onKeyDown}
        disabled={disabled}
        aria-invalid={tooLong || undefined}
        aria-describedby={tooLong ? "question-limit" : undefined}
      />
      <button type="submit" className="send-button" disabled={blocked || !draft.trim() || tooLong}>
        Send
      </button>
      {tooLong && <small className="warn-text" id="question-limit">Use {MAX_LENGTH} characters or fewer.</small>}
    </form>
  );
}

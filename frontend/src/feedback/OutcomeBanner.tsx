import type { DiagnosisResult, DiagnosisVerdict, Outcome } from "./types";

const STATUS_TEXT: Record<Outcome["status"], string> = {
  success: "Success",
  partial: "Partial success",
  failed: "Not successful",
};

export const VERDICT_TEXT: Record<DiagnosisVerdict, string> = {
  correct: "Correct",
  partial: "Partly correct",
  hedged: "Not committed",
  differential: "Plausible, but wrong",
  wrong: "Incorrect",
  missing: "No diagnosis",
};

/** Win / lose banner: final score, and how the diagnosis and the conversation contributed. */
export default function OutcomeBanner({ result, diagnosis }: { result: Outcome; diagnosis: DiagnosisResult }) {
  return (
    <div className={`outcome-banner status-${result.status}`}>
      <div className="outcome-main">
        <span className="outcome-status">{STATUS_TEXT[result.status]}</span>
        <span className="outcome-reason">{result.reason}</span>
      </div>
      <div className="outcome-score" aria-label={`Final score ${result.final_total} of 100`}>
        <strong>{result.final_total}</strong><span>/100</span>
      </div>
      <dl className="outcome-parts">
        <div><dt>Diagnosis · 30%</dt><dd>{VERDICT_TEXT[diagnosis.verdict]} ({result.diagnosis_score})</dd></div>
        <div><dt>Conversation · 70%</dt><dd>{result.process_total}/100</dd></div>
      </dl>
    </div>
  );
}

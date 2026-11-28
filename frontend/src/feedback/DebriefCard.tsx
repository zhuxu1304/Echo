import OutcomeBanner from "./OutcomeBanner";
import type { Debrief } from "./types";

interface Props {
  debrief: Debrief | null;
  error: string | null;
  onOpenFeedback: () => void;
  onReturnToStart: () => void;
}

/** Shown over the consultation room right after finishing: the short version of the debrief. */
export default function DebriefCard({ debrief, error, onOpenFeedback, onReturnToStart }: Props) {
  return (
    <div className="debrief-overlay" role="dialog" aria-modal="false" aria-labelledby="debrief-title">
      <div className="debrief-card">
        <p className="walkout-kicker debrief-kicker">Consultation feedback</p>
        {error && <p className="warn-text">{error}</p>}
        {!debrief && !error && <p className="muted">Preparing your feedback…</p>}
        {debrief && (
          <>
            {debrief.result && debrief.diagnosis && <OutcomeBanner result={debrief.result} diagnosis={debrief.diagnosis} />}
            <h2 id="debrief-title">{debrief.headline}</h2>
            <p className="debrief-summary">{debrief.summary}</p>
            <div className="debrief-columns">
              <div>
                <h3>Went well</h3>
                <ul>{debrief.strengths.slice(0, 3).map((s) => <li key={s.title}>{s.title}</li>)}</ul>
                {debrief.strengths.length === 0 && <p className="muted small">Nothing yet. See the tips.</p>}
              </div>
              <div>
                <h3>To work on</h3>
                <ul>{debrief.improvements.slice(0, 3).map((s) => <li key={s.title}>{s.title}</li>)}</ul>
                {debrief.improvements.length === 0 && <p className="muted small">Nothing major. Well done!</p>}
              </div>
            </div>
          </>
        )}
        <div className="walkout-actions">
          <button type="button" className="primary" onClick={onOpenFeedback}>Read full feedback</button>
          <button type="button" className="secondary" onClick={onReturnToStart}>Back to the start page</button>
        </div>
      </div>
    </div>
  );
}

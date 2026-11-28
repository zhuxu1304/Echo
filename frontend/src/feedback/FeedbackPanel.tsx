import type { ReactNode } from "react";
import type { MissingStatus } from "../types";
import CoachNote from "./CoachNote";
import OutcomeBanner, { VERDICT_TEXT } from "./OutcomeBanner";
import type { Debrief, DiagnosisResult, TopicHint } from "./types";

interface Props {
  debrief: Debrief | null;
  error: string | null;
  onJump: (exchangeId: string) => void;
}

const STATUS_LABEL: Record<MissingStatus, string> = {
  not_asked: "Not asked",
  asked_broadly: "Only asked broadly",
  asked_not_disclosed: "Patient held back",
};

/** Full teaching debrief: summary, strengths, improvements, open topics, and the case's learning points. */
export default function FeedbackPanel({ debrief, error, onJump }: Props) {
  if (error) return <p className="warn-text">{error}</p>;
  if (!debrief) return <p className="muted">Preparing your feedback…</p>;
  if (debrief.outcome === "not_started") return <p className="muted">{debrief.headline}</p>;

  const { arc } = debrief;
  return (
    <div className="feedback">
      {debrief.result && debrief.diagnosis && <OutcomeBanner result={debrief.result} diagnosis={debrief.diagnosis} />}
      <header className={`feedback-hero outcome-${debrief.outcome}`}>
        <p className="feedback-grade">Conversation: {debrief.grade} · {debrief.total}/100</p>
        <h3>{debrief.headline}</h3>
        <p>{debrief.summary}</p>
      </header>

      {debrief.diagnosis && <DiagnosisSection result={debrief.diagnosis} />}

      {debrief.next_steps.length > 0 && (
        <Section title="Your focus for the next attempt">
          <ol className="next-steps">{debrief.next_steps.map((step) => <li key={step}>{step}</li>)}</ol>
        </Section>
      )}

      <Section title="What went well" empty="No strengths detected yet. Try introducing yourself and asking an open question.">
        {debrief.strengths.map((note) => <CoachNote key={note.title} note={note} onJump={onJump} />)}
      </Section>

      <Section title="What to work on" empty="Nothing major to improve. Well done!">
        {debrief.improvements.map((note) => <CoachNote key={note.title} note={note} onJump={onJump} />)}
      </Section>

      <Section title="How the relationship developed">
        <p className="arc-line">
          Trust <strong>{arc.start_trust} → {arc.end_trust}</strong> · Rapport <strong>{arc.start_rapport} → {arc.end_rapport}</strong>
        </p>
        {arc.biggest_gain && <CoachNote note={arc.biggest_gain} onJump={onJump} />}
        {arc.biggest_drop && <CoachNote note={arc.biggest_drop} onJump={onJump} />}
      </Section>

      {debrief.missed_topics.length > 0 && (
        <Section title="Parts of the history still open">
          <p className="small muted">Key areas first. A key area holds information that matters for the diagnosis.</p>
          <ul className="topic-hints">{debrief.missed_topics.map((hint) => <TopicHintRow key={`${hint.group_label}-${hint.label}`} hint={hint} />)}</ul>
        </Section>
      )}

      <details className="teaching">
        <summary>What this case teaches (spoils the diagnosis)</summary>
        <p><strong>Working diagnosis:</strong> {debrief.teaching.working_diagnosis}</p>
        <p>{debrief.teaching.summary}</p>
        <h4>Clinical background</h4>
        <ul>{debrief.teaching.evidence.map((item) => <li key={item.slice(0, 40)}>{item}</li>)}</ul>
      </details>
    </div>
  );
}

function DiagnosisSection({ result }: { result: DiagnosisResult }) {
  return (
    <section className="feedback-section">
      <h3>Your diagnosis</h3>
      <div className={`dx-result verdict-${result.verdict}`}>
        <p className="dx-line">
          <span className="dx-verdict">{VERDICT_TEXT[result.verdict]}</span>
          <span>{result.submitted ? `“${result.submitted}”` : "Nothing submitted"}</span>
          {result.matched && result.verdict !== "correct" && <span className="muted small">recognised as {result.matched}</span>}
        </p>
        <p className="small">{result.feedback}</p>
        <p className="small"><strong>Expected:</strong> {result.expected}</p>
        <p className="dx-method small">
          {result.method === "semantic"
            ? <>Not in the answer key, so a semantic judge rated how close it is: <strong>{result.score}/100</strong> (relative score).</>
            : <>Graded with the case's answer key: <strong>{result.score}/100</strong>.</>}
        </p>
      </div>
    </section>
  );
}

function Section({ title, empty, children }: { title: string; empty?: string; children: ReactNode }) {
  const hasContent = Array.isArray(children) ? children.length > 0 : Boolean(children);
  return (
    <section className="feedback-section">
      <h3>{title}</h3>
      {hasContent ? children : <p className="muted small">{empty}</p>}
    </section>
  );
}

function TopicHintRow({ hint }: { hint: TopicHint }) {
  return (
    <li className={hint.key ? "topic-hint key" : "topic-hint"}>
      <div>
        <strong>{hint.label}</strong> <span className="muted small">· {hint.group_label}</span>
        {hint.key && <span className="badge warn">key</span>}
      </div>
      <span className={`topic-status status-${hint.status}`}>{STATUS_LABEL[hint.status]}</span>
      <p className="small">{hint.hint}</p>
    </li>
  );
}

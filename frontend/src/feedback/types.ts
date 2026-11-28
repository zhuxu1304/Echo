/** Mirrors backend app/analysis/debrief.py. */
import type { MissingStatus } from "../types";

export type CoachingKind = "strength" | "improve" | "info";

export interface Coaching {
  kind: CoachingKind;
  title: string;
  detail: string;
  tip: string;
  example: string;
  turns: number[];
  exchange_id: string | null;
  quote: string;
}

export interface TopicHint {
  label: string;
  group_label: string;
  status: MissingStatus;
  hint: string;
  key: boolean;
}

export interface TurnCoaching {
  exchange_id: string;
  turn_number: number;
  trust_change: number;
  rapport_change: number;
  notes: Coaching[];
}

export interface RelationshipArc {
  start_trust: number;
  start_rapport: number;
  end_trust: number;
  end_rapport: number;
  biggest_drop: Coaching | null;
  biggest_gain: Coaching | null;
}

export interface CaseTeaching {
  working_diagnosis: string;
  summary: string;
  evidence: string[];
}

export type DiagnosisVerdict = "correct" | "partial" | "differential" | "hedged" | "wrong" | "missing";

export interface DiagnosisResult {
  submitted: string | null;
  verdict: DiagnosisVerdict;
  score: number;
  matched: string;
  feedback: string;
  expected: string;
  /** "key": matched the case's answer key; "semantic": relative score from the semantic judge (LLM, or word overlap offline). */
  method: "key" | "semantic";
}

/** Whether the game was won: correct diagnosis and the patient stayed. */
export interface Outcome {
  status: "success" | "partial" | "failed";
  reason: string;
  final_total: number;
  process_total: number;
  diagnosis_score: number;
}

export interface Debrief {
  outcome: "completed" | "walked_out" | "not_started";
  headline: string;
  summary: string;
  total: number;
  grade: string;
  strengths: Coaching[];
  improvements: Coaching[];
  missed_topics: TopicHint[];
  next_steps: string[];
  arc: RelationshipArc;
  turns: TurnCoaching[];
  teaching: CaseTeaching;
  diagnosis: DiagnosisResult | null;
  result: Outcome | null;
}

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
}

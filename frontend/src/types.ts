// Mirrors backend/app/api/schemas.py and app/analysis/*.py

export type Level = "L0" | "L1" | "L2" | "L3";

export interface PersonaView {
  id: string;
  label: string;
  summary: string;
}

export interface CaseView {
  id: string;
  title: string;
  patient_name: string;
  patient_age: number;
  setting: string;
}

export interface FactView {
  id: string;
  topic: string;
  topic_label: string;
  level: Level;
  statement: string;
  reason: string;
}

export interface AttemptView {
  reply: string;
  used_fact_ids: string[];
  illegal_fact_ids: string[];
  accepted: boolean;
  verified: boolean;
  verifier_error: string;
  disputed_fact_ids: string[];
  dispute_reasons: Record<string, string>;
  leaked_fact_ids: string[];
  contradictions: string[];
  fabrications: string[];
}

export interface UsageView {
  stage: string;
  model: string;
  input_tokens: number;
  cached_tokens: number;
  output_tokens: number;
  cost_usd: number | null;
}

export interface ExchangeDebug {
  relationship: RelationshipView | null;
  usage: UsageView[];
  topics: string[];
  topic_labels: string[];
  empathy: boolean;
  needs_clarification: boolean;
  classifier_note: string;
  allowed_new: FactView[];
  withheld: FactView[];
  deferred: FactView[];
  said: FactView[];
  attempts: AttemptView[];
  fallback_used: boolean;
  timings_ms: Record<string, number>;
}

export type PatientMood = "warm" | "neutral" | "uneasy" | "guarded" | "irritated" | "hurt" | "leaving";
export type PatientReaction = "pleased" | "relieved" | "confused" | "annoyed" | "offended" | "puzzled";

/** How the patient feels after a turn; drives the avatar's face and the voice tone. */
export interface PatientEmotion {
  mood: PatientMood;
  reaction: PatientReaction | null;
  intensity: number;
}

export interface ExchangeView {
  id: string;
  parent_id: string | null;
  turn_number: number;
  branch_id: string;
  student_text: string;
  patient_text: string;
  playback: "full" | "partial";
  walked_out: boolean;
  emotion: PatientEmotion;
  debug: ExchangeDebug;
}

export interface BranchView {
  id: string;
  name: string;
  forked_from_exchange_id: string | null;
  head_exchange_id: string | null;
  /** The student ended this attempt: results are unlocked and no more questions are accepted. */
  finished: boolean;
  /** The student's final diagnosis, submitted when finishing. */
  diagnosis: string | null;
}

export interface BranchDetail extends BranchView {
  exchanges: ExchangeView[];
}

export interface SessionView {
  id: string;
  case_id: string;
  case_title: string;
  patient_name: string;
  patient_age: number;
  patient_sex: string;
  patient_avatar: string | null;
  setting: string;
  persona_id: string;
  persona_label: string;
  initial_trust: number;
  initial_rapport: number;
  branches: BranchView[];
}

/** A past consultation in the chat history: continue it while open, fork a retry once ended. */
export interface SessionSummary {
  id: string;
  case_id: string;
  case_title: string;
  patient_name: string;
  patient_age: number;
  created_at: string;
  last_activity: string;
  status: "open" | "ended";
  turns: number;
  branch_count: number;
  /** Most recently active branch that still accepts questions. */
  resume_branch_id: string | null;
  review_branch_id: string;
  /** When every branch has ended: the turn a new attempt forks from. */
  retry_exchange_id: string | null;
  last_student_text: string | null;
  diagnosis: string | null;
}

export interface FactEvidence {
  fact_id: string;
  topic_label: string;
  statement: string;
  exchange_id: string;
  turn_number: number;
  student_text: string;
  patient_text: string;
}

export type MissingStatus = "not_asked" | "asked_broadly" | "asked_not_disclosed";

export interface MissingTopic {
  topic_id: string;
  label: string;
  status: MissingStatus;
  /** What this part of the history covers: a hint for what to ask. */
  description: string;
}

export interface GroupSummary {
  group_id: string;
  label: string;
  confirmed: FactEvidence[];
  missing: MissingTopic[];
}

export interface HistorySection {
  name: string;
  groups: GroupSummary[];
}

export interface RevealedFact {
  fact_id: string;
  topic_label: string;
  statement: string;
}

export interface StructuredHistory {
  sections: HistorySection[];
  confirmed_count: number;
  total_count: number;
  revealed: RevealedFact[] | null;
}

export interface TurnRef {
  exchange_id: string;
  turn_number: number;
  student_text: string;
  patient_text: string;
}

export interface FollowUp {
  group_label: string;
  confirmed: string[];
  unexplored: string[];
  anchor: TurnRef;
}

export interface BranchSide {
  branch_id: string;
  name: string;
  confirmed_count: number;
  first_after_fork: TurnRef | null;
  only_here: FactEvidence[];
  followups: FollowUp[];
}

export interface Comparison {
  fork_turn: number;
  in_both: FactEvidence[];
  a: BranchSide;
  b: BranchSide;
}

export interface RelationshipView {
  signals: string[];
  deltas: Record<string, [number, number]>;
  trust_before: number;
  trust_after: number;
  rapport_before: number;
  rapport_after: number;
}

export interface ScoreItem {
  signal: string;
  label: string;
  points: number;
  exchange_id: string;
  turn_number: number;
  student_text: string;
  /** What to do instead (only for behaviours that cost points). */
  tip: string;
}

export interface ScoreCard {
  total: number;
  grade: string;
  history_points: number;
  history_max: number;
  communication_points: number;
  communication_max: number;
  confirmed_weight: number;
  total_weight: number;
  items: ScoreItem[];
  missed_key_areas: { topic_label: string; weight: number }[];
  turns: number;
  final_trust: number;
  final_rapport: number;
}

export interface OptionItem {
  id: string;
  label: string;
}

export interface DevOptions {
  cases: OptionItem[];
  personas: OptionItem[];
}

/** Result of validating (and optionally adding) an admin-uploaded case. */
export interface CasePreview {
  id: string;
  title: string;
  summary: string;
  working_diagnosis: string;
  patient_name: string;
  patient_age: number;
  patient_sex: string;
  patient_avatar: string | null;
  setting: string;
  sections: number;
  topics: number;
  facts: number;
  personas: number;
  added: boolean;
}

export interface SessionOverrides {
  case_id?: string;
  persona_id?: string;
  initial_trust?: number;
  initial_rapport?: number;
}

export interface PersonaTraits {
  id: string;
  label: string;
  summary: string;
  style: string[];
  initial_trust: [number, number];
  initial_rapport: [number, number];
  trust_threshold: number;
  sensitive_groups: string[];
  sensitive_threshold: number;
  signal_weights: Record<string, [number, number]>;
}

export interface GodFact {
  id: string;
  section: string;
  topic_label: string;
  level: Level;
  weight: number;
  statement: string;
  status: "said" | "locked";
  said_turn: number | null;
}

export interface TimelinePoint {
  turn: number;
  exchange_id: string;
  student_text: string;
  signals: string[];
  deltas: Record<string, [number, number]>;
  trust: number;
  rapport: number;
}

export interface GodView {
  case_id: string;
  case_title: string;
  working_diagnosis: string;
  summary: string;
  evidence: string[];
  persona: PersonaTraits;
  initial_trust: number;
  initial_rapport: number;
  seed: number;
  trust: number;
  rapport: number;
  timeline: TimelinePoint[];
  facts: GodFact[];
}

export interface ModelUsage {
  model: string;
  calls: number;
  input_tokens: number;
  cached_tokens: number;
  output_tokens: number;
  cost_usd: number | null;
}

export interface UsageSummary {
  turns: number;
  calls: number;
  input_tokens: number;
  cached_tokens: number;
  output_tokens: number;
  cost_usd: number;
  cost_complete: boolean;
  by_model: ModelUsage[];
}

export interface TurnScore {
  exchange_id: string;
  turn: number;
  student_text: string;
  total: number;
  history_points: number;
  communication_points: number;
  delta: number;
  trust: number;
  rapport: number;
  signals: string[];
  gained: string[];
}

export interface BranchTimeline {
  branch_id: string;
  name: string;
  is_original: boolean;
  fork_turn: number;
  points: TurnScore[];
  final_total: number;
}

export interface ScoreTree {
  original_branch_id: string;
  initial_total: number;
  branches: BranchTimeline[];
}

import type {
  BranchDetail,
  BranchView,
  CasePreview,
  CaseView,
  Comparison,
  DevOptions,
  ExchangeView,
  GodView,
  ScoreCard,
  ScoreTree,
  SessionOverrides,
  SessionSummary,
  SessionView,
  StructuredHistory,
  UsageSummary,
} from "./types";
import type { Debrief } from "./feedback/types";

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export interface VoiceLatency {
  total_ms: number;
  recording_finalize_ms: number;
  transcription_ms: number;
  reply_ms: number;
  speech_request_ms: number;
  playback_start_ms: number;
}

function detailMessage(body: unknown, fallback: string): string {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0] as { msg?: string };
      return first.msg ?? fallback;
    }
  }
  return fallback;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    });
  } catch {
    throw new ApiError(0, "Cannot reach the backend. Is it running on port 8000?");
  }
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(response.status, detailMessage(body, `Request failed (${response.status})`));
  }
  return body as T;
}

const post = <T>(path: string, payload: unknown) =>
  request<T>(path, { method: "POST", body: JSON.stringify(payload) });

export const api = {
  health: () => request<{ status: string; llm_mode: string; dev_mode_allowed?: boolean }>("/api/health"),
  voiceStatus: () => request<{ available: boolean }>("/api/voice/status"),
  prewarmVoice: () => post<{ warmup_id: string | null }>("/api/voice/prewarm", {}),
  transcribe: (audio: Blob) => binaryRequest<{ text: string }>("/api/voice/transcriptions", audio),
  speech: (exchangeId: string, warmupId?: string | null) =>
    speechRequest(`/api/voice/exchanges/${exchangeId}/speech`, warmupId),
  logVoiceLatency: (exchangeId: string, latency: VoiceLatency) =>
    post<null>(`/api/voice/exchanges/${exchangeId}/latency`, latency),
  listCases: () => request<CaseView[]>("/api/cases"),
  createSession: (overrides: SessionOverrides = {}) => post<SessionView>("/api/sessions", overrides),
  listSessions: (limit = 20) => request<SessionSummary[]>(`/api/sessions?limit=${limit}`),
  deleteSession: (sessionId: string) => request<void>(`/api/sessions/${encodeURIComponent(sessionId)}`, { method: "DELETE" }),
  getSession: (sessionId: string) => request<SessionView>(`/api/sessions/${sessionId}`),
  getBranch: (branchId: string) => request<BranchDetail>(`/api/branches/${branchId}`),
  sendMessage: (branchId: string, text: string, awaitPlayback = false, warmupId?: string | null) =>
    post<ExchangeView>(`/api/branches/${branchId}/messages`, {
      text, await_playback: awaitPlayback, warmup_id: warmupId,
    }),
  completePlayback: (exchangeId: string) =>
    post<ExchangeView>(`/api/voice/exchanges/${exchangeId}/complete`, {}),
  finishBranch: (branchId: string, diagnosis: string | null) =>
    post<BranchView>(`/api/branches/${branchId}/finish`, { diagnosis }),
  fork: (sessionId: string, exchangeId: string) =>
    post<BranchView>(`/api/sessions/${sessionId}/fork`, { exchange_id: exchangeId }),
  compare: (sessionId: string, a: string, b: string) =>
    request<Comparison>(
      `/api/sessions/${sessionId}/compare?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`,
    ),
  history: (branchId: string, reveal: boolean) =>
    request<StructuredHistory>(`/api/branches/${branchId}/history?reveal=${reveal}`),
  debrief: (branchId: string) => request<Debrief>(`/api/branches/${branchId}/debrief`),
  score: (branchId: string) => request<ScoreCard>(`/api/branches/${branchId}/score`),
  scoreTree: (sessionId: string) => request<ScoreTree>(`/api/sessions/${sessionId}/score-tree`),
  /** Validate a case YAML; with dryRun=false also add it until the server restarts. */
  uploadCase: (content: string, dryRun: boolean) =>
    post<CasePreview>("/api/dev/cases", { content, dry_run: dryRun }),
  devOptions: () => request<DevOptions>("/api/dev/options"),
  godView: (branchId: string) => request<GodView>(`/api/dev/branches/${branchId}/god`),
  usage: (sessionId?: string) =>
    request<UsageSummary>(
      sessionId ? `/api/dev/usage?session_id=${encodeURIComponent(sessionId)}` : "/api/dev/usage",
    ),
};

async function binaryRequest<T>(path: string, body: Blob): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, { method: "POST", headers: { "Content-Type": body.type }, body });
  } catch {
    throw new ApiError(0, "Cannot reach the backend.");
  }
  const result: unknown = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(response.status, detailMessage(result, "Voice request failed"));
  return result as T;
}

async function speechRequest(path: string, warmupId?: string | null): Promise<Blob> {
  let response: Response;
  try {
    response = await fetch(path, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ warmup_id: warmupId }),
    });
  }
  catch { throw new ApiError(0, "Cannot reach the backend."); }
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null);
    throw new ApiError(response.status, detailMessage(body, "Voice request failed"));
  }
  return response.blob();
}

export const CASE_TEMPLATE_URL = "/api/dev/cases/template";

export function errorText(err: unknown): string {
  if (err instanceof ApiError || err instanceof Error) return err.message;
  return "Unexpected error";
}

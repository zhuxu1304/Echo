import type {
  BranchDetail,
  BranchView,
  CaseView,
  Comparison,
  DevOptions,
  ExchangeView,
  GodView,
  ScoreCard,
  ScoreTree,
  SessionOverrides,
  SessionView,
  StructuredHistory,
  UsageSummary,
} from "./types";

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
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
  health: () => request<{ status: string; llm_mode: string }>("/api/health"),
  listCases: () => request<CaseView[]>("/api/cases"),
  createSession: (overrides: SessionOverrides = {}) => post<SessionView>("/api/sessions", overrides),
  getSession: (sessionId: string) => request<SessionView>(`/api/sessions/${sessionId}`),
  getBranch: (branchId: string) => request<BranchDetail>(`/api/branches/${branchId}`),
  sendMessage: (branchId: string, text: string) =>
    post<ExchangeView>(`/api/branches/${branchId}/messages`, { text }),
  fork: (sessionId: string, exchangeId: string) =>
    post<BranchView>(`/api/sessions/${sessionId}/fork`, { exchange_id: exchangeId }),
  compare: (sessionId: string, a: string, b: string) =>
    request<Comparison>(
      `/api/sessions/${sessionId}/compare?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`,
    ),
  history: (branchId: string, reveal: boolean) =>
    request<StructuredHistory>(`/api/branches/${branchId}/history?reveal=${reveal}`),
  score: (branchId: string) => request<ScoreCard>(`/api/branches/${branchId}/score`),
  scoreTree: (sessionId: string) => request<ScoreTree>(`/api/sessions/${sessionId}/score-tree`),
  devOptions: () => request<DevOptions>("/api/dev/options"),
  godView: (branchId: string) => request<GodView>(`/api/dev/branches/${branchId}/god`),
  usage: (sessionId?: string) =>
    request<UsageSummary>(
      sessionId ? `/api/dev/usage?session_id=${encodeURIComponent(sessionId)}` : "/api/dev/usage",
    ),
};

export function errorText(err: unknown): string {
  if (err instanceof ApiError || err instanceof Error) return err.message;
  return "Unexpected error";
}

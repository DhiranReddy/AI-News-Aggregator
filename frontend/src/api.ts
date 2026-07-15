import type {
  Article,
  Digest,
  Health,
  Interest,
  NotifierConfig,
  PipelineStatus,
  PipelineRun,
  Source,
  UserProfile,
} from "./types";

const BASE = "/api/v1";

function getToken(): string | null {
  return localStorage.getItem("ai_news_token");
}

function authHeaders(): Record<string, string> {
  const token = getToken();
  if (token) {
    return { Authorization: `Bearer ${token}` };
  }
  return {};
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...authHeaders(),
    ...(init?.headers as Record<string, string> || {}),
  };
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers,
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({ detail: `Request failed: ${res.status}` }));
    throw new Error(body.detail || `Request failed: ${res.status} ${res.statusText}`);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const api = {
  // Auth
  getMe: () => request<UserProfile>("/auth/me"),

  // Health
  health: () => request<Health>("/health"),

  // Sources
  sources: () => request<Source[]>("/sources"),
  createSource: (s: Partial<Source>) =>
    request<Source>("/sources", { method: "POST", body: JSON.stringify(s) }),
  updateSource: (id: string, s: Partial<Source>) =>
    request<Source>(`/sources/${id}`, { method: "PUT", body: JSON.stringify(s) }),
  deleteSource: (id: string) => request<void>(`/sources/${id}`, { method: "DELETE" }),

  // Articles
  articles: (params?: Record<string, string>) => {
    const qs = params ? "?" + new URLSearchParams(params).toString() : "";
    return request<{ items: Article[]; total: number }>(`/articles${qs}`);
  },
  articleFeedback: (id: string, direction: "more" | "less") =>
    request<Article>(`/articles/${id}/feedback`, { method: "POST", body: JSON.stringify({ direction }) }),

  // Digests
  digests: () => request<Digest[]>("/digests?limit=20"),

  // Interests (user-scoped)
  interests: () => request<Interest[]>("/interests"),
  createInterest: (i: Partial<Interest>) =>
    request<Interest>("/interests", { method: "POST", body: JSON.stringify(i) }),
  updateInterest: (id: string, i: Partial<Interest>) =>
    request<Interest>(`/interests/${id}`, { method: "PUT", body: JSON.stringify(i) }),
  deleteInterest: (id: string) => request<void>(`/interests/${id}`, { method: "DELETE" }),

  // Pipeline
  pipelineStatus: () => request<PipelineStatus>("/pipeline/status"),
  pipelineRuns: () => request<PipelineRun[]>("/pipeline/runs"),
  runPipeline: () => request<PipelineStatus>("/pipeline/run", { method: "POST" }),

  // Notifier Config (per-user)
  notifierConfigs: () => request<NotifierConfig[]>("/notifier-config"),
  getNotifierConfig: (channel: string) => request<NotifierConfig>(`/notifier-config/${channel}`),
  upsertNotifierConfig: (channel: string, data: Partial<NotifierConfig>) =>
    request<NotifierConfig>(`/notifier-config/${channel}`, {
      method: "PUT",
      body: JSON.stringify({ channel, ...data }),
    }),
  deleteNotifierConfig: (channel: string) =>
    request<void>(`/notifier-config/${channel}`, { method: "DELETE" }),
  testNotifier: (channel: string) =>
    request<{ status: string; message: string }>(`/notifier-config/test/${channel}`, {
      method: "POST",
    }),
};

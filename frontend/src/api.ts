import type {
  Article,
  Digest,
  Health,
  Interest,
  NotificationAttempt,
  NotifierConfig,
  NotifierStatus,
  PipelineStatus,
  PipelineRun,
  Source,
  SavedArticle,
  UserPreference,
  UserProfile,
} from "./types";

const API_ORIGIN = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");
const BASE = API_ORIGIN ? `${API_ORIGIN}/api/v1` : "/api/v1";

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

function normalizeErrorDetail(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (typeof item === "string") return item;
        if (item && typeof item === "object") {
          const msg = (item as { msg?: string; detail?: string }).msg ?? (item as { detail?: string }).detail;
          if (msg) return String(msg);
          return JSON.stringify(item);
        }
        return String(item);
      })
      .join("; ");
  }
  if (detail && typeof detail === "object") {
    const msg = (detail as { detail?: string; message?: string }).detail ?? (detail as { message?: string }).message;
    if (msg) return String(msg);
    return JSON.stringify(detail);
  }
  return "Request failed";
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
    const message = normalizeErrorDetail((body as { detail?: unknown }).detail ?? body);
    throw new Error(message || `Request failed: ${res.status} ${res.statusText}`);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const api = {
  // Auth
  getMe: () => request<UserProfile>("/auth/me"),
  forgotPassword: (email: string) =>
    request<{ status: string }>("/auth/forgot-password", { method: "POST", body: JSON.stringify({ email }) }),
  resetPassword: (token: string, password: string) =>
    request<{ status: string }>("/auth/reset-password", {
      method: "POST",
      body: JSON.stringify({ token, password }),
    }),
  verifyEmail: (token: string) =>
    request<{ status: string; email: string }>("/auth/verify-email", {
      method: "POST",
      body: JSON.stringify({ token }),
    }),
  resendVerification: () => request<{ status: string }>("/auth/resend-verification", { method: "POST" }),
  deleteAccount: (password: string) =>
    request<void>("/auth/me", { method: "DELETE", body: JSON.stringify({ password }) }),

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
  savedArticles: () => request<SavedArticle[]>("/saved-articles"),
  saveArticle: (articleId: string) =>
    request<SavedArticle>("/saved-articles", { method: "POST", body: JSON.stringify({ article_id: articleId }) }),
  removeSavedArticle: (articleId: string) =>
    request<void>(`/saved-articles/${articleId}`, { method: "DELETE" }),
  updateSavedArticle: (id: string, data: { note?: string; tags?: string[]; is_read?: boolean }) =>
    request<SavedArticle>(`/saved-articles/${id}`, { method: "PATCH", body: JSON.stringify(data) }),

  // Digests
  digests: () => request<Digest[]>("/digests?limit=20"),

  // User preferences
  preferences: () => request<UserPreference>("/preferences"),
  savePreferences: (prefs: Partial<UserPreference>) =>
    request<UserPreference>("/preferences", {
      method: "PUT",
      body: JSON.stringify(prefs),
    }),

  // Interests (user-scoped)
  interests: () => request<Interest[]>("/interests"),
  createInterest: (i: Partial<Interest>) =>
    request<Interest>("/interests", { method: "POST", body: JSON.stringify(i) }),
  updateInterest: (id: string, i: Partial<Interest>) =>
    request<Interest>(`/interests/${id}`, { method: "PUT", body: JSON.stringify(i) }),
  deleteInterest: (id: string) => request<void>(`/interests/${id}`, { method: "DELETE" }),

  // Pipeline
  pipelineStatus: () => request<PipelineStatus>("/pipeline/status"),
  pipelineRuns: (params?: Record<string, string>) => {
    const qs = params ? "?" + new URLSearchParams(params).toString() : "";
    return request<PipelineRun[]>(`/pipeline/runs${qs}`);
  },
  pipelineRunDetail: (id: string) => request<PipelineRun>(`/pipeline/runs/${id}`),
  runPipeline: () => request<PipelineStatus>("/pipeline/run", { method: "POST" }),
  previewPipeline: () => request<{ digests: unknown[]; count: number }>("/pipeline/preview", { method: "POST" }),

  // Global (.env-configured) notifier status
  globalNotifiers: () => request<NotifierStatus[]>("/notifiers"),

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
  notificationAttempts: (limit = 20) =>
    request<NotificationAttempt[]>(`/notifiers/attempts?limit=${limit}`),

  // Evaluation
  qualityReport: () => request<unknown>("/evaluate/report"),
  sampleArticles: (limit?: number, category?: string) => {
    const params = new URLSearchParams();
    if (limit) params.set("limit", String(limit));
    if (category) params.set("category", category);
    return request<unknown[]>(`/evaluate/articles?${params}`);
  },
  nearDuplicates: (limit?: number) => {
    const params = new URLSearchParams();
    if (limit) params.set("limit", String(limit));
    return request<unknown[]>(`/evaluate/duplicates?${params}`);
  },
  topicCoverage: (keywords?: string, sampleSize?: number) => {
    const params = new URLSearchParams();
    if (keywords) params.set("keywords", keywords);
    if (sampleSize) params.set("sample_size", String(sampleSize));
    return request<unknown>(`/evaluate/topics?${params}`);
  },
};

export interface Source {
  id: string;
  name: string;
  source_type: string;
  url: string;
  categories: string[];
  enabled: boolean;
  user_id?: string | null; // null = shared feed from sources.yaml
  freshness_hours?: number | null;
  trust_weight: number;
  health_status?: string;
  last_item_count?: number;
  last_error?: string | null;
  last_fetch_at?: string | null;
  last_success_at?: string | null;
  created_at?: string | null;
}

export interface Article {
  id: string;
  title: string;
  url: string;
  ai_summary?: string | null;
  ai_categories?: string[];
  summary?: string | null;
  source_name?: string | null;
  author?: string | null;
  published_at?: string | null;
  relevance_score: number;
  feedback_score?: number;
  image_url?: string | null;
}

export interface SavedArticle {
  id: string;
  article: Article;
  note: string;
  tags: string[];
  is_read: boolean;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface DigestArticle {
  id: string;
  title: string;
  url: string;
  ai_summary?: string | null;
}

export interface Digest {
  id: string;
  title: string;
  summary?: string | null;
  category?: string | null;
  article_count: number;
  sent_via: string[];
  created_at?: string | null;
  articles: DigestArticle[];
}

export interface Interest {
  id?: string;
  name: string;
  keywords: string[];
  enabled: boolean;
  user_id?: string | null;
  created_at?: string | null;
}

export interface PipelineStatus {
  status: string;
  last_run?: string | null;
  message?: string | null;
}

export interface PipelineRun {
  id: string;
  status: string;
  message?: string | null;
  fetched_articles: number;
  summarized_articles: number;
  summarizer_failures: number;
  fallback_summaries: number;
  digests_created: number;
  source_results: { source_name: string; item_count: number; error?: string | null; timestamp?: string }[];
  skipped: { title: string; reason: string; source: string }[];
  started_at?: string | null;
  finished_at?: string | null;
}

export interface NotifierStatus {
  name: string;
  configured: boolean;
  config_data: Record<string, unknown>;
}

export interface Health {
  status: string;
  database: string;
  sources_count: number;
  notifiers: NotifierStatus[];
  unhealthy_sources: number;
}

export interface UserProfile {
  id: string;
  email: string;
  name: string;
  api_token?: string; // only present in sign-up and login responses
  email_verified?: boolean;
  created_at?: string | null;
}

export interface UserPreference {
  user_id: string;
  digest_mode: string;
  alert_keywords: string[];
  personalization_enabled: boolean;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface NotificationAttempt {
  id: string;
  digest_id: string;
  channel: string;
  success: boolean;
  error?: string | null;
  attempted_at?: string | null;
}

export interface NotifierConfig {
  id?: string;
  user_id: string;
  channel: string;
  config_data: Record<string, unknown>;
  enabled: boolean;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface AuthContextType {
  user: UserProfile | null;
  token: string | null;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, name: string) => Promise<void>;
  logout: () => void;
  loading: boolean;
}

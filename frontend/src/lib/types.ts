export type Role = "owner" | "manager" | "viewer";
export type Lang = "en" | "hi" | "bn";
export type Tone = "natural" | "concise" | "detailed" | "professional";
export type Sentiment = "positive" | "neutral" | "negative";
export type Source = "google" | "csv" | "sample" | "qr" | "places";

export interface User {
  id: string;
  email: string;
  name: string;
  is_admin: boolean;
  is_main_admin?: boolean;
}

export type PlanId = "starter" | "growth" | "pro";
export type Feature = "google_reviews" | "insights" | "pdf_reports" | "scan_funnel" | "review_replies";

export interface PlanInfo {
  id: PlanId;
  label: string;
  features: Feature[];
  max_locations: number;
  max_qr_codes: number;
  ai_requests_per_day: number;
}

export interface Business {
  id: string;
  name: string;
  category: string;
  phone: string;
  email: string;
  website: string;
  address: string;
  brand_color: string;
  welcome_message: string;
  default_language: Lang;
  default_tone: Tone;
  reply_tone: Tone;
  plan: PlanId;
  features: Feature[];
  limits: { max_locations: number; max_qr_codes: number; ai_requests_per_day: number };
  logo_url: string | null;
  role: Role | null;
  created_at: string;
}

export interface Location {
  id: string;
  name: string;
  address: string;
  google_review_url: string;
  google_location_name: string | null;
  last_synced_at: string | null;
  created_at: string;
}

export interface ReviewLink {
  id: string;
  location_id: string;
  slug: string;
  label: string;
  is_active: boolean;
  scan_count: number;
  draft_count: number;
  google_click_count: number;
  created_at: string;
  url: string;
  location_name: string;
  google_review_url: string;
}

export interface Theme {
  theme: string;
  polarity: Sentiment;
}

export interface Review {
  id: string;
  source: Source;
  location_id: string;
  author_name: string;
  rating: number;
  text: string;
  review_created_at: string;
  owner_reply_text: string | null;
  owner_reply_at: string | null;
  sentiment: Sentiment;
  sentiment_score: number;
  themes: Theme[];
  issues: string[];
  resolved_at: string | null;
}

export interface ReviewResponse {
  id: string;
  text: string;
  status: "draft" | "published" | "failed";
  ai_generated: boolean;
  error: string;
  published_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ReviewDetail extends Review {
  responses: ReviewResponse[];
  location_name: string;
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface SeriesPoint {
  period: string;
  count: number;
  avg_rating: number | null;
  positive_pct: number | null;
}

export interface SentimentChange {
  earlier_avg_rating: number;
  recent_avg_rating: number;
  earlier_positive_pct: number;
  recent_positive_pct: number;
  split_at: string;
}

export interface Overview {
  total: number;
  average_rating: number | null;
  with_text: number;
  rating_distribution: Record<string, number>;
  sentiment: Record<Sentiment, number>;
  sources: Partial<Record<Source, number>>;
  response_rate: number | null;
  google_review_count: number;
  series_granularity: "week" | "month";
  series: SeriesPoint[];
  sentiment_change: SentimentChange | null;
  first_review_at: string | null;
  last_review_at: string | null;
  recent_reviews: Review[];
  unresolved_feedback: number;
  qr_funnel: { page_views: number; drafts: number; google_clicks: number } | null;  // null: not in this plan
  google_status: "not_connected" | "active" | "revoked" | "error";
  has_sample_data: boolean;
}

export interface Excerpt {
  review_id: string;
  rating: number;
  text: string;
}

export interface ThemeStat {
  theme: string;
  label: string;
  positive: number;
  negative: number;
  neutral: number;
  mentions: number;
  positive_examples: Excerpt[];
  negative_examples: Excerpt[];
}

export interface Term {
  term: string;
  reviews: number;
}

export interface InsightItem {
  title: string;
  detail: string;
  evidence_review_ids: string[];
}

export interface Insight {
  id: string;
  date_from: string | null;
  date_to: string | null;
  review_count: number;
  provider: string;
  created_at: string;
  range?: { date_from: string; date_to: string };
  observed: {
    average_rating: number | null;
    sentiment: Record<Sentiment, number>;
    sentiment_change: SentimentChange | null;
    sources: Partial<Record<Source, number>>;
    themes: ThemeStat[];
    terms: Term[];
  };
  ai: {
    summary: string;
    compliments: InsightItem[];
    complaints: InsightItem[];
    operational_issues: InsightItem[];
    products_services: { name: string; sentiment: string; evidence_review_ids: string[] }[];
    recommendations: { action: string; rationale: string; priority: "high" | "medium" | "low"; evidence_review_ids: string[] }[];
    reviews_analysed: number;
  };
}

export interface Job {
  id: string;
  kind: "report_pdf" | "google_sync";
  status: "pending" | "running" | "done" | "failed";
  params: Record<string, string | null>;
  result: Record<string, number>;
  error: string;
  file_name: string | null;
  created_at: string;
  finished_at: string | null;
}

export interface Member {
  user_id: string;
  email: string;
  name: string;
  role: Role;
}

export interface GoogleStatus {
  configured: boolean;
  status: "not_connected" | "active" | "revoked" | "error";
  google_email: string | null;
  last_error: string | null;
  linked_locations: Location[];
}

export interface GoogleLocation {
  account_name: string;
  account_display: string;
  location_name: string;
  title: string;
  address: string;
  review_url: string;
}

export interface Usage {
  plan: string;
  today: number;
  daily_limit: number;
  last_30_days: { kind: string; success: boolean; requests: number; input_tokens: number; output_tokens: number }[];
}

export interface ImportResult {
  created: number;
  updated: number;
  unchanged: number;
  errors: string[];
  error_count: number;
}

export interface PublicLink {
  business_name: string;
  category: string;
  location_name: string;
  address: string;
  brand_color: string;
  welcome_message: string;
  logo_url: string | null;
  google_review_url: string;
  default_language: Lang;
  default_tone: Tone;
}

export interface ReviewFilters {
  rating?: number[];
  sentiment?: Sentiment;
  date_from?: string;
  date_to?: string;
  responded?: boolean;
  q?: string;
  source?: Source;
  theme?: string;
  sort?: "newest" | "oldest" | "lowest" | "highest";
  page?: number;
  page_size?: number;
}

export interface Partner {
  id: string;
  email: string;
  name: string;
  is_active: boolean;
  created_at: string;
  blocked_by_setting: boolean;
  known_logins: string[];
}

export interface RotatedLogin {
  username: string;
  password: string;
  businesses: string[];
}

export interface AdminClient {
  user_id: string;
  username: string;
  name: string;
}

export interface AdminBusiness {
  id: string;
  name: string;
  category: string;
  is_paused: boolean;
  plan: PlanId;
  created_at: string;
  review_count: number;
  open_complaints: number;
  clients: AdminClient[];
  ai_keys: number;
  qr_url: string;
}

export interface AdminBusinessIn {
  name: string;
  category: string;
  phone: string;
  address: string;
  google_review_url: string;
  default_language: Lang;
  client_username: string;
  client_password: string;
  plan: PlanId;
}

export interface AIKey {
  id: string;
  label: string;
  provider: string;
  model: string;
  base_url: string;
  key_hint: string;
  priority: number;
  last_error: string;
  last_used_at: string | null;
  created_at: string;
}

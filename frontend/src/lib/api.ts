import type {
  AdminBusiness, AdminBusinessIn, AdminClient, AIKey, Business, GoogleLocation, GoogleStatus, ImportResult, Insight, Job, Lang, Location, Member, Overview, PlanId, PlanInfo,
  Page, Partner, RotatedLogin, PublicLink, Review, ReviewDetail, ReviewFilters, ReviewLink, ReviewResponse, Role, Term, ThemeStat, Tone,
  Usage, User,
} from "./types";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

type Body = object | FormData | undefined;

function errorMessage(data: unknown, status: number): string {
  const detail = (data as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail[0]?.msg) {
    // Pydantic validation error: show the first problem in plain words.
    const field = detail[0].loc?.slice(-1)[0];
    const msg = String(detail[0].msg).replace(/^Value error, /, "");
    return field && field !== "body" ? `${String(field).replace(/_/g, " ")}: ${msg}` : msg;
  }
  if (status === 429) return "Too many requests. Please wait a moment.";
  if (status >= 500) return "Something went wrong on our side. Please try again.";
  return `Request failed (${status})`;
}

async function request<T>(method: string, path: string, body?: Body): Promise<T> {
  const headers: Record<string, string> = { "X-Requested-With": "fetch" };
  let payload: BodyInit | undefined;
  if (body instanceof FormData) payload = body;
  else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  let res: Response;
  try {
    res = await fetch(`/api/v1${path}`, { method, headers, body: payload, credentials: "same-origin" });
  } catch {
    throw new ApiError(0, "Can't reach the server. Check your internet connection.");
  }
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, errorMessage(data, res.status));
  return data as T;
}

const get = <T>(p: string) => request<T>("GET", p);
const post = <T>(p: string, b?: Body) => request<T>("POST", p, b ?? {});
const patch = <T>(p: string, b: Body) => request<T>("PATCH", p, b);
const put = <T>(p: string, b: Body) => request<T>("PUT", p, b);
const del = <T = void>(p: string) => request<T>("DELETE", p);

export function qs(params: object): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === "") continue;
    if (Array.isArray(v)) v.forEach((x) => sp.append(k, String(x)));
    else sp.set(k, String(v));
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
}

export interface DateRange {
  date_from?: string;
  date_to?: string;
}

const B = (id: string) => `/businesses/${id}`;

export const api = {
  // auth
  me: () => get<User>("/auth/me"),
  login: (username: string, password: string) => post<User>("/auth/login", { username, password }),
  logout: () => post<void>("/auth/logout"),
  updateMe: (name: string) => patch<User>("/auth/me", { name }),
  changePassword: (current_password: string, new_password: string) =>
    post<void>("/auth/change-password", { current_password, new_password }),
  requestReset: (email: string) => post<{ message: string }>("/auth/password-reset/request", { email }),
  confirmReset: (token: string, password: string) => post<void>("/auth/password-reset/confirm", { token, password }),

  // businesses
  businesses: () => get<Business[]>("/businesses"),
  business: (id: string) => get<Business>(B(id)),
  createBusiness: (body: Partial<Business> & { name: string; google_review_url?: string }) => post<Business>("/businesses", body),
  updateBusiness: (id: string, body: Partial<Business>) => patch<Business>(B(id), body),
  deleteBusiness: (id: string) => del(B(id)),
  uploadLogo: (id: string, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return put<Business>(`${B(id)}/logo`, fd);
  },
  deleteLogo: (id: string) => del<Business>(`${B(id)}/logo`),
  usage: (id: string) => get<Usage>(`${B(id)}/usage`),

  members: (id: string) => get<Member[]>(`${B(id)}/members`),
  addMember: (id: string, email: string, role: Role) => post<Member>(`${B(id)}/members`, { email, role }),
  changeRole: (id: string, m: Member, role: Role) => patch<Member>(`${B(id)}/members/${m.user_id}`, { email: m.email, role }),
  removeMember: (id: string, userId: string) => del(`${B(id)}/members/${userId}`),

  locations: (id: string) => get<Location[]>(`${B(id)}/locations`),
  createLocation: (id: string, body: { name: string; address?: string; google_review_url?: string }) =>
    post<Location>(`${B(id)}/locations`, body),
  updateLocation: (id: string, locId: string, body: Partial<Location>) => patch<Location>(`${B(id)}/locations/${locId}`, body),

  links: (id: string) => get<ReviewLink[]>(`${B(id)}/links`),
  createLink: (id: string, location_id: string, label: string) => post<ReviewLink>(`${B(id)}/links`, { location_id, label }),
  updateLink: (id: string, linkId: string, body: { label?: string; is_active?: boolean }) =>
    patch<ReviewLink>(`${B(id)}/links/${linkId}`, body),
  qrUrl: (id: string, linkId: string, format: "png" | "svg" | "pdf" = "png") =>
    `/api/v1${B(id)}/links/${linkId}/qr?format=${format}`,

  // reviews
  reviews: (id: string, f: ReviewFilters) => get<Page<Review>>(`${B(id)}/reviews${qs(f)}`),
  review: (id: string, reviewId: string) => get<ReviewDetail>(`${B(id)}/reviews/${reviewId}`),
  exportUrl: (id: string, f: ReviewFilters) => `/api/v1${B(id)}/reviews/export.csv${qs({ ...f, page: undefined, page_size: undefined, sort: undefined })}`,
  generateReply: (id: string, reviewId: string, body: { tone?: Tone; language?: Lang }) =>
    post<ReviewResponse>(`${B(id)}/reviews/${reviewId}/responses/generate`, body),
  createReply: (id: string, reviewId: string, text: string) => post<ReviewResponse>(`${B(id)}/reviews/${reviewId}/responses`, { text }),
  editReply: (id: string, respId: string, text: string) => patch<ReviewResponse>(`${B(id)}/responses/${respId}`, { text }),
  deleteReply: (id: string, respId: string) => del(`${B(id)}/responses/${respId}`),
  publishReply: (id: string, respId: string) => post<ReviewResponse>(`${B(id)}/responses/${respId}/publish`),
  importCsv: (id: string, file: File, locationId?: string) => {
    const fd = new FormData();
    fd.append("file", file);
    if (locationId) fd.append("location_id", locationId);
    return post<ImportResult>(`${B(id)}/reviews/import`, fd);
  },
  loadSample: (id: string) => post<{ loaded: number }>(`${B(id)}/reviews/sample`),
  removeSample: (id: string) => del(`${B(id)}/reviews/sample`),

  // analytics
  overview: (id: string, r: DateRange) => get<Overview>(`${B(id)}/analytics/overview${qs(r)}`),
  themes: (id: string, r: DateRange) =>
    get<{ review_count: number; themes: ThemeStat[]; terms: Term[] }>(`${B(id)}/analytics/themes${qs(r)}`),
  latestInsight: (id: string) => get<Insight | null>(`${B(id)}/insights/latest`),
  createInsight: (id: string, r: DateRange) => post<Insight>(`${B(id)}/insights`, r),

  complaints: (id: string, status?: "open" | "resolved", page = 1) => get<Page<Review>>(`${B(id)}/complaints${qs({ status, page })}`),
  resolveComplaint: (id: string, reviewId: string, resolved: boolean) => patch<Review>(`${B(id)}/complaints/${reviewId}`, { resolved }),

  reports: (id: string) => get<Job[]>(`${B(id)}/reports`),
  createReport: (id: string, r: DateRange) => post<Job>(`${B(id)}/reports`, r),
  job: (id: string, jobId: string) => get<Job>(`${B(id)}/jobs/${jobId}`),
  reportDownloadUrl: (id: string, jobId: string) => `/api/v1${B(id)}/reports/${jobId}/download`,

  // google
  googleStatus: (id: string) => get<GoogleStatus>(`${B(id)}/google`),
  googleConnect: (id: string) => post<{ auth_url: string }>(`${B(id)}/google/connect`),
  googleDisconnect: (id: string) => del(`${B(id)}/google`),
  googleLocations: (id: string) => get<GoogleLocation[]>(`${B(id)}/google/locations`),
  linkGoogleLocation: (id: string, locId: string, g: GoogleLocation) =>
    post<Location>(`${B(id)}/locations/${locId}/google`, {
      account_name: g.account_name, location_name: g.location_name, review_url: g.review_url,
    }),
  unlinkGoogleLocation: (id: string, locId: string) => del<Location>(`${B(id)}/locations/${locId}/google`),
  googleSync: (id: string) => post<Job>(`${B(id)}/google/sync`),

  // public (customer page)
  publicLink: (slug: string) => get<PublicLink>(`/public/links/${slug}`),
  suggestions: (slug: string, body: { rating: number; liked: string[]; text: string; language: Lang }) =>
    post<{ suggestions: string[] }>(`/public/links/${slug}/suggestions`, body),
  submitReview: (slug: string, body: { rating: number; text: string; chips: string[] }) =>
    post<{ customer_label: string }>(`/public/links/${slug}/reviews`, body),
  googleClick: (slug: string) => post<void>(`/public/links/${slug}/events`, { type: "google_click" }),

  // admin (platform owner)
  adminBusinesses: () => get<AdminBusiness[]>("/admin/businesses"),
  adminCreateBusiness: (body: AdminBusinessIn) => post<AdminBusiness>("/admin/businesses", body),
  adminUpdateBusiness: (id: string, body: { is_paused?: boolean; plan?: PlanId }) => patch<AdminBusiness>(`/admin/businesses/${id}`, body),
  adminPlans: () => get<PlanInfo[]>("/admin/plans"),
  adminAddClient: (id: string, body: { username: string; password: string; name?: string }) =>
    post<AdminClient>(`/admin/businesses/${id}/clients`, body),
  adminResetPassword: (id: string, userId: string, password: string) =>
    put<void>(`/admin/businesses/${id}/clients/${userId}/password`, { password }),
  adminRemoveClient: (id: string, userId: string) => del(`/admin/businesses/${id}/clients/${userId}`),
  adminAiKeys: (id: string) => get<AIKey[]>(`/admin/businesses/${id}/ai-keys`),
  adminAddAiKey: (id: string, body: { provider: string; model: string; api_key: string; base_url?: string; label?: string }) =>
    post<AIKey>(`/admin/businesses/${id}/ai-keys`, body),
  adminDeleteAiKey: (id: string, keyId: string) => del(`/admin/businesses/${id}/ai-keys/${keyId}`),
  adminPartners: () => get<Partner[]>("/admin/partners"),
  adminAddPartner: (body: { username: string; password: string; name?: string }) => post<Partner>("/admin/partners", body),
  adminSwitchPartner: (id: string, is_active: boolean) => patch<Partner>(`/admin/partners/${id}`, { is_active }),
  adminResetPartnerPassword: (id: string, password: string) => put<void>(`/admin/partners/${id}/password`, { password }),
  adminRotatePartnerLogins: (id: string) => post<RotatedLogin[]>(`/admin/partners/${id}/logins/reset`),
};

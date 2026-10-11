import type { Sentiment, Source } from "./types";

export const THEME_LABELS: Record<string, string> = {
  staff: "Staff behaviour",
  service: "Service",
  pricing: "Pricing & value",
  waiting_time: "Waiting time & speed",
  quality: "Product quality",
  cleanliness: "Cleanliness",
  availability: "Stock & variety",
  payment: "Payment options",
  ambience: "Ambience & space",
};

export const SOURCE_LABELS: Record<Source, string> = {
  google: "Google",
  csv: "CSV import",
  sample: "Sample data",
  qr: "QR page",
  places: "Google (top 5)",
};

export const SENTIMENT_TONE: Record<Sentiment, "green" | "gray" | "red"> = {
  positive: "green",
  neutral: "gray",
  negative: "red",
};

const dateFmt = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", year: "numeric" });
const dateTimeFmt = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });

export const formatDate = (iso: string | null | undefined) => (iso ? dateFmt.format(new Date(iso)) : "—");
export const formatDateTime = (iso: string | null | undefined) => (iso ? dateTimeFmt.format(new Date(iso)) : "—");

export function relativeTime(iso: string, now = Date.now()): string {
  const s = Math.round((now - new Date(iso).getTime()) / 1000);
  if (s < 60) return "just now";
  const m = Math.round(s / 60);
  if (m < 60) return `${m} min ago`;
  const h = Math.round(m / 60);
  if (h < 24) return `${h}h ago`;
  const d = Math.round(h / 24);
  if (d < 30) return `${d}d ago`;
  return formatDate(iso);
}

export const pct = (part: number, total: number) => (total ? Math.round((100 * part) / total) : 0);

/** Today minus n days as YYYY-MM-DD in local time (for <input type="date">). */
export function isoDaysAgo(n: number, from = new Date()): string {
  const d = new Date(from);
  d.setDate(d.getDate() - n);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export const RANGE_PRESETS = [
  { label: "Last 30 days", days: 30 },
  { label: "Last 90 days", days: 90 },
  { label: "Last 12 months", days: 365 },
  { label: "All time", days: 0 },
] as const;

export function presetRange(days: number): { date_from?: string; date_to?: string } {
  return days ? { date_from: isoDaysAgo(days), date_to: isoDaysAgo(0) } : {};
}

export function describeRange(r: { date_from?: string; date_to?: string }): string {
  if (!r.date_from && !r.date_to) return "All time";
  return `${r.date_from ? formatDate(r.date_from) : "Beginning"} – ${r.date_to ? formatDate(r.date_to) : "Today"}`;
}

export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    // Older Android browsers / non-secure contexts.
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand("copy");
    ta.remove();
    return ok;
  }
}

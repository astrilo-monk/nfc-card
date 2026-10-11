import { useState } from "react";
import { describeRange, formatDate, presetRange, RANGE_PRESETS, relativeTime, SOURCE_LABELS, THEME_LABELS } from "../lib/format";
import type { DateRange } from "../lib/api";
import { ISSUE_LABELS, LIKE_LABELS } from "../lib/i18n";
import type { Review, Sentiment, Source } from "../lib/types";
import { Badge, cx, Input, Select, Stars } from "./ui";

export function SourceBadge({ source }: { source: Source }) {
  return <Badge tone={source === "google" || source === "places" ? "blue" : source === "sample" ? "violet" : "gray"}>{SOURCE_LABELS[source]}</Badge>;
}

export function SentimentBadge({ sentiment }: { sentiment: Sentiment }) {
  const tone = sentiment === "positive" ? "blue" : sentiment === "negative" ? "red" : "gray";
  return <Badge tone={tone}>{sentiment[0].toUpperCase() + sentiment.slice(1)}</Badge>;
}

export function ReviewRow({ review, onOpen, compact }: { review: Review; onOpen?: () => void; compact?: boolean }) {
  const Tag = onOpen ? "button" : "div";
  return (
    <Tag type={onOpen ? "button" : undefined} onClick={onOpen}
      className={cx("block w-full px-5 py-4 text-left sm:px-6", onOpen && "transition-colors hover:bg-ink-50 focus-visible:bg-ink-50")}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <Stars rating={review.rating} />
        <span className="text-sm font-semibold text-ink-900">{review.author_name || "Anonymous"}</span>
        <span className="text-xs text-ink-400" title={formatDate(review.review_created_at)}>{relativeTime(review.review_created_at)}</span>
        <span className="ml-auto flex gap-1.5">
          {review.source !== "google" && <SourceBadge source={review.source} />}
          {review.owner_reply_text ? <Badge tone="green">Replied</Badge> : !compact && <Badge>No reply</Badge>}
        </span>
      </div>
      {review.text ? (
        <p className={cx("mt-1.5 text-sm leading-relaxed text-ink-700", compact ? "line-clamp-2" : "line-clamp-3")}>{review.text}</p>
      ) : (
        <p className="mt-1.5 text-sm italic text-ink-400">Rating only, no text</p>
      )}
      {review.issues?.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {review.issues.map((i) => (
            <Badge key={i} tone={review.rating >= 4 ? "blue" : "red"}>{(review.rating >= 4 ? LIKE_LABELS : ISSUE_LABELS)[i] ?? i}</Badge>
          ))}
        </div>
      )}
      {!compact && !review.issues?.length && review.themes.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {review.themes.map((t) => (
            <span key={t.theme} className={cx("rounded px-1.5 py-0.5 text-[11px] font-medium",
              t.polarity === "negative" ? "bg-red-50 text-red-700" : t.polarity === "positive" ? "bg-sky-50 text-sky-800" : "bg-ink-100 text-ink-600")}>
              {THEME_LABELS[t.theme] ?? t.theme}
            </span>
          ))}
        </div>
      )}
    </Tag>
  );
}

/** Preset + custom date range control. Dates are inclusive, interpreted in IST by the API. */
export function RangePicker({ value, onChange }: { value: DateRange; onChange: (r: DateRange) => void }) {
  const presetIdx = RANGE_PRESETS.findIndex((p) => {
    const r = presetRange(p.days);
    return r.date_from === value.date_from && r.date_to === value.date_to;
  });
  const [custom, setCustom] = useState(presetIdx === -1);
  return (
    <div className="flex flex-wrap items-center gap-2">
      <label htmlFor="range" className="sr-only">Date range</label>
      <Select id="range" className="w-auto" value={custom ? "custom" : String(presetIdx)}
        onChange={(e) => {
          if (e.target.value === "custom") return setCustom(true);
          setCustom(false);
          onChange(presetRange(RANGE_PRESETS[Number(e.target.value)].days));
        }}>
        {RANGE_PRESETS.map((p, i) => <option key={p.label} value={i}>{p.label}</option>)}
        <option value="custom">Custom range…</option>
      </Select>
      {custom && (
        <>
          <Input type="date" aria-label="From date" className="w-auto" value={value.date_from ?? ""} max={value.date_to}
            onChange={(e) => onChange({ ...value, date_from: e.target.value || undefined })} />
          <span className="text-sm text-ink-400">to</span>
          <Input type="date" aria-label="To date" className="w-auto" value={value.date_to ?? ""} min={value.date_from}
            onChange={(e) => onChange({ ...value, date_to: e.target.value || undefined })} />
        </>
      )}
    </div>
  );
}

export function RangeNote({ range, count }: { range: DateRange; count?: number }) {
  return (
    <p className="text-xs text-ink-500">
      {describeRange(range)}{count !== undefined && ` · ${count} review${count === 1 ? "" : "s"}`}
    </p>
  );
}

export function StatTile({ label, value, sub, children }: { label: string; value: React.ReactNode; sub?: React.ReactNode; children?: React.ReactNode }) {
  return (
    <div className="bg-white p-5 sm:p-6">
      <p className="text-sm font-medium text-ink-500">{label}</p>
      <p className="mt-2 text-[30px] font-semibold leading-none tracking-[-0.03em] tabular-nums text-ink-900 sm:text-[34px]">{value}</p>
      {sub && <div className="mt-2.5 text-xs leading-relaxed text-ink-500">{sub}</div>}
      {children}
    </div>
  );
}

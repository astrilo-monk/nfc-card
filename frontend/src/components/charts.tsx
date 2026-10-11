import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { pct } from "../lib/format";
import type { SeriesPoint, Sentiment, ThemeStat } from "../lib/types";

// Single series in the brand green. Sentiment diverges blue <-> red with a gray midpoint (not green <-> red,
// the pair colour-blind readers confuse most).
export const VIZ = {
  series: "#187a60",
  positive: "#2a78d6",
  neutral: "#c3cac6",
  negative: "#e34948",
  grid: "#eaeeec",
  axis: "#949c98",
};

const periodLabel = (p: string, g: "week" | "month") =>
  g === "month"
    ? new Date(`${p}-01T00:00:00`).toLocaleDateString("en-IN", { month: "short", year: "2-digit" })
    : new Date(`${p}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short" });

const tooltipStyle = {
  contentStyle: { borderRadius: 12, border: "1px solid #dde2df", boxShadow: "0 12px 32px -16px rgba(21,26,24,.3)", fontSize: 13 },
  labelStyle: { color: "#151a18", fontWeight: 600, marginBottom: 2 },
};

export function VolumeChart({ series, granularity }: { series: SeriesPoint[]; granularity: "week" | "month" }) {
  const data = series.map((s) => ({ ...s, label: periodLabel(s.period, granularity) }));
  return (
    <div className="h-56" role="img" aria-label={`Reviews per ${granularity}`}>
      <ResponsiveContainer>
        <BarChart data={data} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke={VIZ.grid} />
          <XAxis dataKey="label" tickLine={false} axisLine={false} tick={{ fontSize: 12, fill: VIZ.axis }} minTickGap={12} />
          <YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={{ fontSize: 12, fill: VIZ.axis }} />
          <Tooltip {...tooltipStyle} cursor={{ fill: "rgba(42,120,214,0.08)" }} formatter={(v: number) => [v, "Reviews"]} />
          <Bar dataKey="count" fill={VIZ.series} radius={[4, 4, 0, 0]} maxBarSize={28} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function RatingTrendChart({ series, granularity }: { series: SeriesPoint[]; granularity: "week" | "month" }) {
  const data = series.map((s) => ({ ...s, label: periodLabel(s.period, granularity) }));
  return (
    <div className="h-56" role="img" aria-label={`Average rating per ${granularity}`}>
      <ResponsiveContainer>
        <LineChart data={data} margin={{ top: 8, right: 12, left: -20, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke={VIZ.grid} />
          <XAxis dataKey="label" tickLine={false} axisLine={false} tick={{ fontSize: 12, fill: VIZ.axis }} minTickGap={12} />
          <YAxis domain={[1, 5]} ticks={[1, 2, 3, 4, 5]} tickLine={false} axisLine={false} tick={{ fontSize: 12, fill: VIZ.axis }} />
          <Tooltip {...tooltipStyle} cursor={{ stroke: VIZ.axis, strokeDasharray: "3 3" }}
            formatter={(v: number, _n, item) => [`${v} ★ (${item.payload.count} reviews)`, "Avg rating"]} />
          <Line type="linear" dataKey="avg_rating" stroke={VIZ.series} strokeWidth={2}
            dot={{ r: 4, fill: VIZ.series, stroke: "#fff", strokeWidth: 2 }} activeDot={{ r: 5 }} connectNulls isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export function RatingBars({ distribution, total }: { distribution: Record<string, number>; total: number }) {
  const max = Math.max(1, ...Object.values(distribution));
  return (
    <ul className="space-y-2.5">
      {["5", "4", "3", "2", "1"].map((star) => {
        const n = distribution[star] ?? 0;
        return (
          <li key={star} className="grid grid-cols-[2.5rem_1fr_4.5rem] items-center gap-3 text-sm" title={`${star} star: ${n} reviews`}>
            <span className="font-medium text-ink-700">{star} ★</span>
            <span className="h-2.5 rounded-full bg-ink-100">
              <span className="block h-full rounded-full" style={{ width: `${(100 * n) / max}%`, background: VIZ.series }} />
            </span>
            <span className="text-right tabular-nums text-ink-600">{n} <span className="text-ink-400">· {pct(n, total)}%</span></span>
          </li>
        );
      })}
    </ul>
  );
}

const SENT_LABEL: Record<Sentiment, string> = { positive: "Positive", neutral: "Neutral", negative: "Negative" };

export function SentimentBar({ sentiment }: { sentiment: Record<Sentiment, number> }) {
  const total = sentiment.positive + sentiment.neutral + sentiment.negative;
  const keys: Sentiment[] = ["positive", "neutral", "negative"];
  return (
    <div>
      <div className="flex h-3 gap-[2px] overflow-hidden rounded-full" role="img"
        aria-label={keys.map((k) => `${SENT_LABEL[k]} ${pct(sentiment[k], total)}%`).join(", ")}>
        {keys.filter((k) => sentiment[k]).map((k) => (
          <span key={k} style={{ width: `${pct(sentiment[k], total)}%`, background: VIZ[k] }} title={`${SENT_LABEL[k]}: ${sentiment[k]}`} />
        ))}
      </div>
      <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-sm">
        {keys.map((k) => (
          <li key={k} className="flex items-center gap-2 text-ink-600">
            <span className="size-2.5 rounded-sm" style={{ background: VIZ[k] }} aria-hidden />
            {SENT_LABEL[k]} <span className="font-medium tabular-nums text-ink-900">{sentiment[k]}</span>
            <span className="text-ink-400">({pct(sentiment[k], total)}%)</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Diverging bars: praise to the right, complaints to the left, per theme. */
export function ThemeBars({ themes, onSelect }: { themes: ThemeStat[]; onSelect?: (theme: string) => void }) {
  const max = Math.max(1, ...themes.flatMap((t) => [t.positive, t.negative]));
  return (
    <div>
      <div className="mb-2 grid grid-cols-[1fr_8.5rem_1fr] text-xs font-medium text-ink-500 sm:grid-cols-[1fr_11rem_1fr]">
        <span className="flex items-center justify-end gap-1.5 pr-2"><span className="size-2 rounded-sm" style={{ background: VIZ.negative }} /> Complaints</span>
        <span />
        <span className="flex items-center gap-1.5 pl-2"><span className="size-2 rounded-sm" style={{ background: VIZ.positive }} /> Praise</span>
      </div>
      <ul className="space-y-1">
        {themes.map((t) => (
          <li key={t.theme}>
            <button type="button" onClick={() => onSelect?.(t.theme)} disabled={!onSelect}
              className="grid w-full grid-cols-[1fr_8.5rem_1fr] items-center rounded-md py-1.5 text-sm enabled:hover:bg-ink-50 sm:grid-cols-[1fr_11rem_1fr]"
              title={`${t.label}: ${t.negative} negative, ${t.positive} positive, ${t.neutral} neutral mentions`}>
              <span className="flex items-center justify-end gap-2 pr-2">
                <span className="tabular-nums text-ink-600">{t.negative || ""}</span>
                <span className="h-3 rounded-l-[4px]" style={{ width: `${(70 * t.negative) / max}%`, background: VIZ.negative }} />
              </span>
              <span className="truncate px-1 text-center font-medium text-ink-800">{t.label}</span>
              <span className="flex items-center gap-2 pl-2">
                <span className="h-3 rounded-r-[4px]" style={{ width: `${(70 * t.positive) / max}%`, background: VIZ.positive }} />
                <span className="tabular-nums text-ink-600">{t.positive || ""}</span>
              </span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

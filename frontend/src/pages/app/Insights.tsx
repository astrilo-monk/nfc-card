import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { BarChart3, ChevronDown, Eye, Sparkles } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { RangePicker, RangeNote } from "../../components/bits";
import { ThemeBars } from "../../components/charts";
import { Alert, Badge, Button, Card, CardHeader, EmptyState, PageHeader, Skeleton, Stars } from "../../components/ui";
import { api, type DateRange } from "../../lib/api";
import { describeRange, formatDateTime, presetRange } from "../../lib/format";
import { useBid, useCan } from "../../lib/hooks";
import type { Insight, InsightItem } from "../../lib/types";

export default function Insights() {
  const bid = useBid();
  const nav = useNavigate();
  const [range, setRange] = useState<DateRange>(presetRange(90));
  const themes = useQuery({ queryKey: ["themes", bid, range], queryFn: () => api.themes(bid, range) });

  return (
    <>
      <PageHeader title="Insights" description="What customers praise and complain about, based only on your actual reviews."
        actions={<RangePicker value={range} onChange={setRange} />} />

      <section aria-labelledby="observed" className="space-y-6">
        <div className="flex items-center gap-2">
          <Eye className="size-4 text-ink-500" aria-hidden />
          <h2 id="observed" className="text-sm font-semibold uppercase tracking-wide text-ink-600">Observed facts</h2>
          <span className="text-xs text-ink-400">Counted directly from review text and ratings</span>
        </div>
        {themes.isPending ? <Skeleton className="h-72 rounded-xl" /> : themes.isError ? <Alert tone="red">{themes.error.message}</Alert> : (
          <div className="grid gap-6 lg:grid-cols-[1.5fr_1fr]">
            <Card>
              <CardHeader title="Topics customers mention" description={<RangeNote range={range} count={themes.data.review_count} />} />
              <div className="p-5">
                {themes.data.themes.length ? (
                  <>
                    <ThemeBars themes={themes.data.themes} onSelect={(t) => nav(`../reviews?theme=${t}`)} />
                    <p className="mt-4 text-xs text-ink-500">Tap a topic to read those reviews. Topics are detected from keywords, so check the reviews for context.</p>
                  </>
                ) : <EmptyState icon={<BarChart3 className="size-5" />} title="No topics found">There are no reviews with text in this period.</EmptyState>}
              </div>
            </Card>
            <div className="space-y-6">
              <Card>
                <CardHeader title="Frequently mentioned words" description="Words or phrases used in at least 2 reviews" />
                <div className="flex flex-wrap gap-2 p-5">
                  {themes.data.terms.length ? themes.data.terms.map((t) => (
                    <button key={t.term} onClick={() => nav(`../reviews?q=${encodeURIComponent(t.term)}`)}
                      className="rounded-full bg-ink-100 px-3 py-1 text-sm text-ink-700 hover:bg-ink-200">
                      {t.term} <span className="text-ink-400">{t.reviews}</span>
                    </button>
                  )) : <p className="text-sm text-ink-500">Not enough text yet.</p>}
                </div>
              </Card>
              <ExamplesCard themes={themes.data.themes} />
            </div>
          </div>
        )}
      </section>

      <AiSection range={range} />
    </>
  );
}

function ExamplesCard({ themes }: { themes: { label: string; negative_examples: { review_id: string; rating: number; text: string }[] }[] }) {
  const complaints = themes.filter((t) => t.negative_examples.length).slice(0, 3);
  if (!complaints.length) return null;
  return (
    <Card>
      <CardHeader title="What unhappy customers said" description="Representative excerpts" />
      <ul className="divide-y divide-ink-100">
        {complaints.map((t) => (
          <li key={t.label} className="px-5 py-3">
            <p className="text-xs font-medium text-ink-500">{t.label}</p>
            <p className="mt-1 text-sm text-ink-800">“{t.negative_examples[0].text}”</p>
          </li>
        ))}
      </ul>
    </Card>
  );
}

function AiSection({ range }: { range: DateRange }) {
  const bid = useBid();
  const qc = useQueryClient();
  const canGenerate = useCan("manager");
  const latest = useQuery({ queryKey: ["insight", bid], queryFn: () => api.latestInsight(bid) });
  const gen = useMutation({ mutationFn: () => api.createInsight(bid, range), onSuccess: (d) => qc.setQueryData(["insight", bid], d) });
  const snap = latest.data;
  const snapRange = snap ? { date_from: snap.range?.date_from || undefined, date_to: snap.range?.date_to || undefined } : null;

  return (
    <section aria-labelledby="ai" className="mt-10 space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-2">
          <Sparkles className="size-4 text-amber-600" aria-hidden />
          <h2 id="ai" className="text-sm font-semibold uppercase tracking-wide text-ink-600">AI interpretation</h2>
          <Badge tone="amber">Can be wrong. Check the evidence.</Badge>
        </div>
        {canGenerate && <Button onClick={() => gen.mutate()} loading={gen.isPending}><Sparkles className="size-4" /> {snap ? "Refresh insights" : "Generate insights"}</Button>}
      </div>
      {gen.isError && <Alert tone="red">{gen.error.message}</Alert>}
      {latest.isPending ? <Skeleton className="h-48 rounded-xl" /> : !snap ? (
        <Card><EmptyState icon={<Sparkles className="size-5" />} title="No AI insights yet">
          Generate a summary of compliments, complaints and suggested actions. Every point links to the reviews it's based on.
        </EmptyState></Card>
      ) : (
        <InsightView snap={snap} rangeLabel={describeRange(snapRange!)} />
      )}
    </section>
  );
}

function InsightView({ snap, rangeLabel }: { snap: Insight; rangeLabel: string }) {
  const ai = snap.ai;
  const PRIORITY = { high: "red", medium: "amber", low: "gray" } as const;
  return (
    <div className="space-y-6">
      <Card className="p-5">
        <p className="text-xs text-ink-500">{rangeLabel} · {ai.reviews_analysed} of {snap.review_count} reviews analysed · generated {formatDateTime(snap.created_at)} · {snap.provider}</p>
        <p className="mt-2 text-[15px] leading-relaxed text-ink-800">{ai.summary}</p>
      </Card>

      {ai.recommendations.length > 0 && (
        <Card>
          <CardHeader title="Suggested actions" />
          <ul className="divide-y divide-ink-100">
            {ai.recommendations.map((r, i) => (
              <li key={i} className="px-5 py-4">
                <div className="flex items-start gap-3">
                  <Badge tone={PRIORITY[r.priority]}>{r.priority}</Badge>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-medium text-ink-900">{r.action}</p>
                    <p className="mt-0.5 text-sm text-ink-500">{r.rationale}</p>
                    <Evidence ids={r.evidence_review_ids} />
                  </div>
                </div>
              </li>
            ))}
          </ul>
        </Card>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <ItemsCard title="What customers like" items={ai.compliments} />
        <ItemsCard title="Recurring complaints" items={ai.complaints} />
        <ItemsCard title="Operational problems" items={ai.operational_issues} />
        <ItemsCard title="Products & services mentioned"
          items={ai.products_services.map((p) => ({ title: p.name, detail: `Mentioned with ${p.sentiment} sentiment.`, evidence_review_ids: p.evidence_review_ids }))} />
      </div>
    </div>
  );
}

function ItemsCard({ title, items }: { title: string; items: InsightItem[] }) {
  return (
    <Card>
      <CardHeader title={title} />
      {items.length ? (
        <ul className="divide-y divide-ink-100">
          {items.map((it, i) => (
            <li key={i} className="px-5 py-3.5">
              <p className="text-sm font-medium">{it.title}</p>
              <p className="mt-0.5 text-sm text-ink-600">{it.detail}</p>
              <Evidence ids={it.evidence_review_ids} />
            </li>
          ))}
        </ul>
      ) : <p className="px-5 py-4 text-sm text-ink-500">Nothing supported by the reviews.</p>}
    </Card>
  );
}

function Evidence({ ids }: { ids: string[] }) {
  const bid = useBid();
  const [open, setOpen] = useState(false);
  const reviews = useQueries({
    queries: ids.map((id) => ({ queryKey: ["review", bid, id], queryFn: () => api.review(bid, id), enabled: open, staleTime: 60_000 })),
  });
  return (
    <div className="mt-2">
      <button type="button" onClick={() => setOpen(!open)} aria-expanded={open}
        className="inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline">
        Based on {ids.length} review{ids.length === 1 ? "" : "s"} <ChevronDown className={`size-3.5 transition-transform ${open ? "rotate-180" : ""}`} />
      </button>
      {open && (
        <ul className="mt-2 space-y-2">
          {reviews.map((q, i) => (
            <li key={ids[i]} className="rounded-md bg-ink-50 px-3 py-2 text-sm">
              {q.data ? (<><Stars rating={q.data.rating} /> <span className="ml-1 text-ink-700">{q.data.text || "(rating only)"}</span></>)
                : q.isError ? <span className="text-ink-400">Review no longer available</span> : <Skeleton className="h-4 w-3/4" />}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

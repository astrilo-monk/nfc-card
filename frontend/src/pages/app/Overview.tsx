import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, CheckCircle2, Circle, MessageSquareText } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { RangePicker, RangeNote, ReviewRow, StatTile } from "../../components/bits";
import { LockedLine } from "../../components/PlanGate";
import { RatingBars, RatingTrendChart, SentimentBar, VolumeChart } from "../../components/charts";
import { Alert, Button, Card, CardHeader, cx, EmptyState, PageHeader, Skeleton, Stars, useToast } from "../../components/ui";
import { api, type DateRange } from "../../lib/api";
import { pct, presetRange } from "../../lib/format";
import { useBid, useBusiness, useCan, useMe } from "../../lib/hooks";

export default function Overview() {
  const bid = useBid();
  const business = useBusiness().data!;
  const isAdmin = !!useMe().data?.is_admin;
  const [range, setRange] = useState<DateRange>(presetRange(90));
  const q = useQuery({ queryKey: ["overview", bid, range], queryFn: () => api.overview(bid, range) });
  const d = q.data;

  return (
    <>
      <PageHeader title={`Good to see you`} description={`Here's how ${business.name} is doing.`}
        actions={<RangePicker value={range} onChange={setRange} />} />

      {isAdmin && d?.has_sample_data && (
        <div className="mb-4"><Alert tone="blue" title="You're looking at sample data"
          action={<Link to="../settings?tab=import" className="text-sm font-medium underline">Remove sample data</Link>}>
          Sample reviews are demo content, not real customers. Remove them once your real reviews are in.
        </Alert></div>
      )}
      {isAdmin && d?.google_status === "revoked" && (
        <div className="mb-4"><Alert tone="red" title="Google connection needs attention"
          action={<Link to="../settings?tab=google" className="text-sm font-medium underline">Reconnect</Link>}>
          Google access expired or was revoked, so reviews are not syncing.
        </Alert></div>
      )}

      {q.isPending ? <OverviewSkeleton /> : q.isError ? <Alert tone="red">{q.error.message}</Alert> : d && d.total === 0 && !d.recent_reviews.length ? (
        isAdmin ? <GettingStarted googleConnected={d.google_status === "active"} /> : (
          <Card><EmptyState icon={<MessageSquareText className="size-5" />} title="No reviews yet">
            They'll appear here as customers scan your QR code.
          </EmptyState></Card>
        )
      ) : d && (
        <div className="space-y-6">
          {/* One strip, hairline dividers: reads as a single summary rather than four separate boxes. */}
          <div className="grid grid-cols-2 gap-px overflow-hidden rounded-2xl bg-ink-200/80 shadow-card ring-1 ring-ink-200/80 lg:grid-cols-4">
            <StatTile label="Reviews" value={d.total} sub={<RangeNote range={range} />} />
            <StatTile label="Average rating" value={d.average_rating?.toFixed(2) ?? "—"}
              sub={d.average_rating ? <Stars rating={Math.round(d.average_rating)} /> : "No ratings in period"} />
            <StatTile label="Positive sentiment" value={d.total ? `${pct(d.sentiment.positive, d.total)}%` : "—"}
              sub={`${d.sentiment.negative} negative review${d.sentiment.negative === 1 ? "" : "s"}`} />
            <StatTile label="Google reply rate" value={d.response_rate !== null ? `${d.response_rate}%` : "—"}
              sub={d.response_rate !== null ? `of ${d.google_review_count} Google reviews` :
                isAdmin ? <Link to="../settings?tab=google" className="text-brand-700 hover:underline">Connect Google to track</Link> : "Not tracked yet"} />
          </div>

          {d.total > 0 && (
            <div className="grid gap-6 lg:grid-cols-2">
              <Card>
                <CardHeader title={`Reviews per ${d.series_granularity}`} description="New reviews in the selected period" />
                <div className="p-4 pt-5"><VolumeChart series={d.series} granularity={d.series_granularity} /></div>
              </Card>
              <Card>
                <CardHeader title="Average rating over time" description={`Per ${d.series_granularity}, 1–5 stars`} />
                <div className="p-4 pt-5"><RatingTrendChart series={d.series} granularity={d.series_granularity} /></div>
              </Card>
              <Card>
                <CardHeader title="Rating distribution" />
                <div className="p-5"><RatingBars distribution={d.rating_distribution} total={d.total} /></div>
              </Card>
              <Card>
                <CardHeader title="Sentiment" description="From each review's words and star rating" />
                <div className="space-y-4 p-5">
                  <SentimentBar sentiment={d.sentiment} />
                  {d.sentiment_change && (
                    <p className="rounded-lg bg-ink-50 px-3 py-2.5 text-sm text-ink-700">
                      Average rating went from <b>{d.sentiment_change.earlier_avg_rating}</b> in the earlier half of this period
                      to <b>{d.sentiment_change.recent_avg_rating}</b> recently. Positive share: {d.sentiment_change.earlier_positive_pct}% → {d.sentiment_change.recent_positive_pct}%.
                    </p>
                  )}
                </div>
              </Card>
            </div>
          )}

          <div className="grid gap-6 lg:grid-cols-[1.6fr_1fr]">
            <Card>
              <CardHeader title="Latest reviews" action={<Link to="../reviews" className="inline-flex items-center gap-1 text-sm font-medium text-brand-700 hover:underline">All reviews <ArrowRight className="size-3.5" /></Link>} />
              <div className="divide-y divide-ink-100">
                {d.recent_reviews.map((r) => <ReviewRow key={r.id} review={r} compact />)}
              </div>
            </Card>
            <div className="space-y-6">
              <Card className="p-5">
                <p className="text-sm font-medium">Complaints</p>
                <p className="mt-1 text-sm text-ink-500">
                  {d.unresolved_feedback ? `${d.unresolved_feedback} open complaint${d.unresolved_feedback === 1 ? "" : "s"} from unhappy customers.` : "No open complaints."}
                </p>
                <Link to="../complaints" className="mt-3 inline-flex items-center gap-1 text-sm font-medium text-brand-700 hover:underline">View complaints <ArrowRight className="size-3.5" /></Link>
              </Card>
              <Card className="p-5">
                <p className="text-sm font-medium">QR page activity (all time)</p>
                {d.qr_funnel ? <>
                  <dl className="mt-3 grid grid-cols-3 gap-2 text-center">
                    {[["Page opens", d.qr_funnel.page_views], ["AI drafts", d.qr_funnel.drafts], ["Opened Google", d.qr_funnel.google_clicks]].map(([l, v]) => (
                      <div key={l} className="rounded-xl bg-ink-50 px-2 py-3 ring-1 ring-inset ring-ink-200/60">
                        <dd className="text-xl font-semibold tabular-nums">{v}</dd>
                        <dt className="mt-0.5 text-xs text-ink-500">{l}</dt>
                      </div>
                    ))}
                  </dl>
                  <p className="mt-3 text-xs text-ink-500">“Opened Google” counts taps on the Google button. Whether a review was actually posted is only known once it appears in your Google reviews.</p>
                </> : <LockedLine feature="scan_funnel" className="mt-3" />}
              </Card>
            </div>
          </div>
        </div>
      )}
    </>
  );
}

function OverviewSkeleton() {
  return (
    <div className="space-y-6">
      <Skeleton className="h-32 rounded-2xl" />
      <div className="grid gap-6 lg:grid-cols-2"><Skeleton className="h-72 rounded-2xl" /><Skeleton className="h-72 rounded-2xl" /></div>
    </div>
  );
}

function GettingStarted({ googleConnected }: { googleConnected: boolean }) {
  const bid = useBid();
  const qc = useQueryClient();
  const toast = useToast();
  const canEdit = useCan("manager");
  const links = useQuery({ queryKey: ["links", bid], queryFn: () => api.links(bid) });
  const hasUrl = !!links.data?.some((l) => l.google_review_url);
  const sample = useMutation({
    mutationFn: () => api.loadSample(bid),
    onSuccess: () => { qc.invalidateQueries(); toast("success", "Sample data loaded"); },
  });
  const steps = [
    { done: hasUrl, title: "Add your Google review link", body: "So the QR page can send customers to Google.", to: "../settings?tab=locations" },
    { done: false, title: "Print your QR code", body: "Put it at the counter or on the bill.", to: "../qr" },
    { done: googleConnected, title: "Bring in your reviews", body: "Connect Google Business Profile, or import a CSV export.", to: "../settings?tab=google" },
  ];
  return (
    <Card>
      <EmptyState icon={<MessageSquareText className="size-5" />} title="No reviews yet">
        {canEdit ? "Your dashboard fills in as reviews arrive. Here's how to get started:"
          : "Your dashboard fills in as customers scan your QR code and leave reviews."}
      </EmptyState>
      {canEdit && <ol className="mx-auto max-w-lg space-y-2 px-5 pb-6">
        {steps.map((s) => (
          <li key={s.title}>
            <Link to={s.to} className="flex items-start gap-3 rounded-xl p-3.5 ring-1 ring-ink-200 transition-colors hover:bg-ink-50 hover:ring-ink-300">
              {s.done ? <CheckCircle2 className="mt-0.5 size-5 shrink-0 text-brand-700" /> : <Circle className="mt-0.5 size-5 shrink-0 text-ink-300" />}
              <span><span className={cx("block text-sm font-semibold", s.done && "text-ink-500 line-through decoration-ink-300")}>{s.title}</span>
                <span className="text-sm leading-relaxed text-ink-500">{s.body}</span></span>
            </Link>
          </li>
        ))}
      </ol>}
      {canEdit && (
        <div className="border-t border-ink-100 px-5 py-4 text-center text-sm text-ink-500">
          Just exploring? <Button variant="ghost" size="sm" onClick={() => sample.mutate()} loading={sample.isPending}>Load sample data</Button>
        </div>
      )}
    </Card>
  );
}

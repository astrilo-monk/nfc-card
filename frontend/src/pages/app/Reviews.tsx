import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, Download, MessageSquareText, Search, Send, Sparkles, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { ReviewRow, SentimentBadge, SourceBadge } from "../../components/bits";
import { LockedLine } from "../../components/PlanGate";
import { Alert, Badge, Button, ButtonLink, Card, cx, Drawer, EmptyState, Input, PageHeader, Select, Skeleton, Spinner, Stars, Textarea, useToast } from "../../components/ui";
import { api } from "../../lib/api";
import { copyText, formatDate, formatDateTime, THEME_LABELS } from "../../lib/format";
import { useBid, useBusiness, useCan, useFeature } from "../../lib/hooks";
import type { Lang, ReviewFilters, ReviewResponse, Tone } from "../../lib/types";

const PAGE_SIZE = 20;

/** Filters live in the URL so they survive reloads and can be linked to (e.g. from Insights). */
function useFilters(): [ReviewFilters, (patch: Partial<ReviewFilters>) => void] {
  const [sp, setSp] = useSearchParams();
  const filters: ReviewFilters = {
    rating: sp.getAll("rating").map(Number).filter(Boolean),
    sentiment: (sp.get("sentiment") as ReviewFilters["sentiment"]) || undefined,
    responded: sp.get("responded") === null ? undefined : sp.get("responded") === "true",
    q: sp.get("q") || undefined,
    source: (sp.get("source") as ReviewFilters["source"]) || undefined,
    theme: sp.get("theme") || undefined,
    date_from: sp.get("date_from") || undefined,
    date_to: sp.get("date_to") || undefined,
    sort: (sp.get("sort") as ReviewFilters["sort"]) || "newest",
    page: Number(sp.get("page") || 1),
  };
  const update = (patch: Partial<ReviewFilters>) => {
    const next = { ...filters, page: 1, ...patch };
    const out = new URLSearchParams();
    for (const [k, v] of Object.entries(next)) {
      if (v === undefined || v === "" || (k === "page" && v === 1) || (k === "sort" && v === "newest")) continue;
      if (Array.isArray(v)) v.forEach((x) => out.append(k, String(x)));
      else out.set(k, String(v));
    }
    setSp(out, { replace: true });
  };
  return [filters, update];
}

export default function Reviews() {
  const bid = useBid();
  const [filters, setFilters] = useFilters();
  const [openId, setOpenId] = useState<string | null>(null);
  const [search, setSearch] = useState(filters.q ?? "");
  const q = useQuery({
    queryKey: ["reviews", bid, filters],
    queryFn: () => api.reviews(bid, { ...filters, page_size: PAGE_SIZE }),
    placeholderData: keepPreviousData,
  });

  useEffect(() => {
    const t = setTimeout(() => search !== (filters.q ?? "") && setFilters({ q: search || undefined }), 350);
    return () => clearTimeout(t);
  }, [search]); // eslint-disable-line react-hooks/exhaustive-deps

  const pages = q.data ? Math.max(1, Math.ceil(q.data.total / PAGE_SIZE)) : 1;
  const active = Object.entries(filters).some(([k, v]) => !["page", "sort"].includes(k) && (Array.isArray(v) ? v.length : v !== undefined));

  return (
    <>
      <PageHeader title="Reviews" description="Every review from Google sync, CSV imports and sample data, in one place."
        actions={<ButtonLink href={api.exportUrl(bid, filters)} download><Download className="size-4" /> Export CSV</ButtonLink>} />

      <Card className="mb-4 p-3">
        <div className="flex flex-col gap-2 lg:flex-row lg:flex-wrap lg:items-center">
          <div className="relative lg:w-64">
            <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-ink-400" aria-hidden />
            <Input aria-label="Search reviews" placeholder="Search text or name" value={search} onChange={(e) => setSearch(e.target.value)} className="pl-9" />
          </div>
          <div className="flex flex-wrap items-center gap-1" role="group" aria-label="Filter by stars">
            {[5, 4, 3, 2, 1].map((s) => {
              const on = filters.rating?.includes(s);
              return (
                <button key={s} type="button" aria-pressed={on}
                  onClick={() => setFilters({ rating: on ? filters.rating!.filter((x) => x !== s) : [...(filters.rating ?? []), s] })}
                  className={cx("h-9 rounded-lg px-2.5 text-sm font-medium ring-1 ring-inset", on ? "bg-brand-700 text-white ring-brand-700" : "bg-white text-ink-700 ring-ink-200 hover:bg-ink-50")}>
                  {s}★
                </button>
              );
            })}
          </div>
          <div className="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap">
            <Select aria-label="Sentiment" className="sm:w-40" value={filters.sentiment ?? ""} onChange={(e) => setFilters({ sentiment: (e.target.value || undefined) as ReviewFilters["sentiment"] })}>
              <option value="">Any sentiment</option><option value="positive">Positive</option><option value="neutral">Neutral</option><option value="negative">Negative</option>
            </Select>
            <Select aria-label="Reply status" className="sm:w-40" value={filters.responded === undefined ? "" : String(filters.responded)}
              onChange={(e) => setFilters({ responded: e.target.value === "" ? undefined : e.target.value === "true" })}>
              <option value="">Any reply status</option><option value="false">Not replied</option><option value="true">Replied</option>
            </Select>
            <Select aria-label="Topic" className="sm:w-44" value={filters.theme ?? ""} onChange={(e) => setFilters({ theme: e.target.value || undefined })}>
              <option value="">Any topic</option>
              {Object.entries(THEME_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </Select>
            <Select aria-label="Source" className="sm:w-40" value={filters.source ?? ""} onChange={(e) => setFilters({ source: (e.target.value || undefined) as ReviewFilters["source"] })}>
              <option value="">All sources</option><option value="google">Google</option><option value="csv">CSV import</option><option value="sample">Sample data</option><option value="qr">QR page</option><option value="places">Google (top 5)</option>
            </Select>
            <Input type="date" aria-label="From date" className="sm:w-auto" value={filters.date_from ?? ""} onChange={(e) => setFilters({ date_from: e.target.value || undefined })} />
            <Input type="date" aria-label="To date" className="sm:w-auto" value={filters.date_to ?? ""} onChange={(e) => setFilters({ date_to: e.target.value || undefined })} />
            <Select aria-label="Sort" className="sm:w-36" value={filters.sort} onChange={(e) => setFilters({ sort: e.target.value as ReviewFilters["sort"] })}>
              <option value="newest">Newest first</option><option value="oldest">Oldest first</option><option value="lowest">Lowest rating</option><option value="highest">Highest rating</option>
            </Select>
          </div>
          {active && <Button variant="ghost" size="sm" onClick={() => { setSearch(""); setFilters({ rating: [], sentiment: undefined, responded: undefined, q: undefined, source: undefined, theme: undefined, date_from: undefined, date_to: undefined }); }}>Clear filters</Button>}
        </div>
      </Card>

      <Card>
        {q.isPending ? (
          <div className="divide-y divide-ink-100">{[0, 1, 2, 3].map((i) => <div key={i} className="space-y-2 px-5 py-4"><Skeleton className="h-4 w-48" /><Skeleton className="h-4 w-full" /></div>)}</div>
        ) : q.isError ? (
          <div className="p-5"><Alert tone="red">{q.error.message}</Alert></div>
        ) : q.data.items.length === 0 ? (
          <EmptyState icon={<MessageSquareText className="size-5" />} title={active ? "No reviews match these filters" : "No reviews yet"}>
            {active ? "Try removing a filter." : "Connect Google or import a CSV in Settings to see reviews here."}
          </EmptyState>
        ) : (
          <>
            <div className="flex items-center justify-between border-b border-ink-100 px-5 py-2.5 text-xs text-ink-500">
              <span>{q.data.total} review{q.data.total === 1 ? "" : "s"}</span>
              {q.isFetching && <span>Updating…</span>}
            </div>
            <div className="divide-y divide-ink-100">
              {q.data.items.map((r) => <ReviewRow key={r.id} review={r} onOpen={() => setOpenId(r.id)} />)}
            </div>
            {pages > 1 && (
              <nav className="flex items-center justify-between border-t border-ink-100 px-5 py-3" aria-label="Pagination">
                <Button variant="secondary" size="sm" disabled={filters.page! <= 1} onClick={() => setFilters({ page: filters.page! - 1 })}>Previous</Button>
                <span className="text-sm text-ink-500">Page {filters.page} of {pages}</span>
                <Button variant="secondary" size="sm" disabled={filters.page! >= pages} onClick={() => setFilters({ page: filters.page! + 1 })}>Next</Button>
              </nav>
            )}
          </>
        )}
      </Card>

      <Drawer open={!!openId} onClose={() => setOpenId(null)} title="Review">
        {openId && <ReviewDetailPanel reviewId={openId} />}
      </Drawer>
    </>
  );
}

function ReviewDetailPanel({ reviewId }: { reviewId: string }) {
  const bid = useBid();
  const business = useBusiness().data!;
  const isManager = useCan("manager");
  const hasReplies = useFeature("review_replies");
  const canEdit = isManager && hasReplies;
  const qc = useQueryClient();
  const toast = useToast();
  const [tone, setTone] = useState<Tone>(business.reply_tone);
  const [language, setLanguage] = useState<Lang>(business.default_language);
  const detail = useQuery({ queryKey: ["review", bid, reviewId], queryFn: () => api.review(bid, reviewId) });
  const google = useQuery({ queryKey: ["google", bid], queryFn: () => api.googleStatus(bid) });
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["review", bid, reviewId] });
    qc.invalidateQueries({ queryKey: ["reviews", bid] });
  };
  const generate = useMutation({ mutationFn: () => api.generateReply(bid, reviewId, { tone, language }), onSuccess: refresh, onError: (e) => toast("error", e.message) });
  const [own, setOwn] = useState<string | null>(null);
  const saveOwn = useMutation({
    mutationFn: () => api.createReply(bid, reviewId, own ?? ""),
    onSuccess: () => { setOwn(null); refresh(); },
    onError: (e) => toast("error", e.message),
  });

  if (detail.isPending) return <Spinner />;
  if (detail.isError) return <div className="p-5"><Alert tone="red">{detail.error.message}</Alert></div>;
  const r = detail.data;
  const canPublish = r.source === "google" && google.data?.status === "active";

  return (
    <div className="space-y-6 p-5">
      <div>
        <div className="flex flex-wrap items-center gap-2">
          <Stars rating={r.rating} size="md" />
          <SentimentBadge sentiment={r.sentiment} />
          <SourceBadge source={r.source} />
        </div>
        <p className="mt-2 text-sm text-ink-500">{r.author_name || "Anonymous"} · {formatDate(r.review_created_at)} · {r.location_name}</p>
        <p className="mt-3 whitespace-pre-wrap text-[15px] leading-relaxed text-ink-800">{r.text || <span className="italic text-ink-400">Rating only, no text</span>}</p>
        {r.themes.length > 0 && (
          <p className="mt-3 text-xs text-ink-500">Topics detected: {r.themes.map((t) => `${THEME_LABELS[t.theme] ?? t.theme} (${t.polarity})`).join(", ")}</p>
        )}
      </div>

      {r.owner_reply_text && (
        <div className="rounded-lg bg-emerald-50/70 p-4 ring-1 ring-emerald-200">
          <p className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-emerald-800">Published reply {r.owner_reply_at && <span className="font-normal normal-case">· {formatDate(r.owner_reply_at)}</span>}</p>
          <p className="mt-1.5 whitespace-pre-wrap text-sm text-ink-800">{r.owner_reply_text}</p>
        </div>
      )}

      <div>
        <h3 className="text-sm font-semibold">Reply drafts</h3>
        {canEdit ? (
          <div className="mt-3 flex flex-wrap items-end gap-2">
            <Select aria-label="Reply tone" className="w-36" value={tone} onChange={(e) => setTone(e.target.value as Tone)}>
              <option value="professional">Professional</option><option value="natural">Warm</option><option value="concise">Short</option><option value="detailed">Detailed</option>
            </Select>
            <Select aria-label="Reply language" className="w-32" value={language} onChange={(e) => setLanguage(e.target.value as Lang)}>
              <option value="en">English</option><option value="hi">Hindi</option><option value="bn">Bengali</option>
            </Select>
            <Button onClick={() => generate.mutate()} loading={generate.isPending}><Sparkles className="size-4" /> Draft with AI</Button>
            <Button variant="ghost" onClick={() => setOwn("")} disabled={own !== null}>Write my own</Button>
          </div>
        ) : isManager ? <LockedLine feature="review_replies" className="mt-2" />
          : <p className="mt-2 text-sm text-ink-500">You have view-only access.</p>}
        {r.source !== "google" && <p className="mt-3 text-xs text-ink-500">This review isn't from Google sync, so replies can be copied but not published from here.</p>}
        {r.source === "google" && google.data && google.data.status !== "active" && <p className="mt-3 text-xs text-ink-500">Connect Google in Settings to publish replies directly.</p>}
        <div className="mt-4 space-y-3">
          {own !== null && (
            <div className="rounded-lg p-3 ring-1 ring-ink-200">
              <Textarea aria-label="Your reply" rows={4} maxLength={4000} autoFocus value={own} onChange={(e) => setOwn(e.target.value)} />
              <div className="mt-2 flex gap-2">
                <Button size="sm" onClick={() => saveOwn.mutate()} loading={saveOwn.isPending} disabled={!own.trim()}>Save draft</Button>
                <Button size="sm" variant="ghost" onClick={() => setOwn(null)}>Cancel</Button>
              </div>
            </div>
          )}
          {r.responses.length === 0 && own === null && <p className="text-sm text-ink-400">No drafts yet.</p>}
          {r.responses.map((resp) => <ResponseEditor key={resp.id} resp={resp} canEdit={canEdit} canPublish={canPublish} onChange={refresh} />)}
        </div>
      </div>
    </div>
  );
}

function ResponseEditor({ resp, canEdit, canPublish, onChange }: { resp: ReviewResponse; canEdit: boolean; canPublish: boolean; onChange: () => void }) {
  const bid = useBid();
  const toast = useToast();
  const [text, setText] = useState(resp.text);
  const dirty = text.trim() !== resp.text;
  const save = useMutation({ mutationFn: () => api.editReply(bid, resp.id, text), onSuccess: () => { onChange(); toast("success", "Draft saved"); }, onError: (e) => toast("error", e.message) });
  const publish = useMutation({ mutationFn: () => api.publishReply(bid, resp.id), onSuccess: () => { onChange(); toast("success", "Reply published on Google"); }, onError: (e) => { onChange(); toast("error", e.message); } });
  const remove = useMutation({ mutationFn: () => api.deleteReply(bid, resp.id), onSuccess: onChange });
  const published = resp.status === "published";

  return (
    <div className={cx("rounded-lg p-3 ring-1", published ? "bg-emerald-50/50 ring-emerald-200" : "bg-white ring-ink-200")}>
      <div className="mb-2 flex flex-wrap items-center gap-1.5 text-xs">
        {published ? <Badge tone="green">Published {formatDateTime(resp.published_at)}</Badge> : resp.ai_generated ? <Badge tone="amber">AI draft · not published</Badge> : <Badge>Your draft · not published</Badge>}
        {resp.status === "failed" && <Badge tone="red">Publish failed</Badge>}
        <span className="text-ink-400">{formatDateTime(resp.updated_at)}</span>
      </div>
      {published || !canEdit ? (
        <p className="whitespace-pre-wrap text-sm text-ink-800">{resp.text}</p>
      ) : (
        <Textarea aria-label="Reply text" rows={4} maxLength={4000} value={text} onChange={(e) => setText(e.target.value)} />
      )}
      {resp.error && <p className="mt-2 text-xs text-red-700">{resp.error}</p>}
      <div className="mt-2 flex flex-wrap gap-2">
        <Button size="sm" variant="secondary" onClick={async () => (await copyText(text)) && toast("success", "Copied")}><Copy className="size-3.5" /> Copy</Button>
        {canEdit && !published && (
          <>
            {dirty && <Button size="sm" variant="secondary" onClick={() => save.mutate()} loading={save.isPending}>Save</Button>}
            {canPublish && <Button size="sm" disabled={dirty} title={dirty ? "Save your changes first" : undefined} onClick={() => publish.mutate()} loading={publish.isPending}><Send className="size-3.5" /> Publish to Google</Button>}
            <Button size="sm" variant="ghost" aria-label="Delete draft" onClick={() => remove.mutate()}><Trash2 className="size-3.5" /></Button>
          </>
        )}
      </div>
    </div>
  );
}

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Inbox, RotateCcw } from "lucide-react";
import { useState } from "react";
import { Alert, Badge, Button, Card, EmptyState, PageHeader, Segmented, Skeleton, Stars } from "../../components/ui";
import { api } from "../../lib/api";
import { formatDateTime } from "../../lib/format";
import { useBid } from "../../lib/hooks";
import { ISSUE_LABELS } from "../../lib/i18n";

/** 1-3 star reviews customers sent from the QR page, with the problems they ticked. */
export default function Complaints() {
  const bid = useBid();
  const qc = useQueryClient();
  const [status, setStatus] = useState<"open" | "resolved" | "all">("open");
  const [page, setPage] = useState(1);
  const q = useQuery({
    queryKey: ["complaints", bid, status, page],
    queryFn: () => api.complaints(bid, status === "all" ? undefined : status, page),
    placeholderData: keepPreviousData,
  });
  const update = useMutation({
    mutationFn: ({ id, resolved }: { id: string; resolved: boolean }) => api.resolveComplaint(bid, id, resolved),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["complaints", bid] }); qc.invalidateQueries({ queryKey: ["overview", bid] }); },
  });
  const pages = q.data ? Math.max(1, Math.ceil(q.data.total / q.data.page_size)) : 1;

  return (
    <>
      <PageHeader title="Complaints" description="What unhappy customers told you from the QR page (1–3 stars). Fix it, then mark it resolved." />
      <div className="mb-4">
        <Segmented label="Status" value={status} onChange={(v) => { setStatus(v); setPage(1); }}
          options={[{ value: "open", label: "Open" }, { value: "resolved", label: "Resolved" }, { value: "all", label: "All" }]} />
      </div>
      <Card>
        {q.isPending ? <div className="space-y-3 p-5"><Skeleton className="h-16" /><Skeleton className="h-16" /></div>
          : q.isError ? <div className="p-5"><Alert tone="red">{q.error.message}</Alert></div>
          : q.data.items.length === 0 ? (
            <EmptyState icon={<Inbox className="size-5" />} title={status === "open" ? "No open complaints" : "Nothing here"}>
              When a customer gives 1–3 stars on your QR page, what they ticked shows up here.
            </EmptyState>
          ) : (
            <ul className="divide-y divide-ink-100">
              {q.data.items.map((c) => (
                <li key={c.id} className="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-start">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <Stars rating={c.rating} />
                      <span className="text-sm font-medium">{c.author_name}</span>
                      <span className="text-xs text-ink-400">{formatDateTime(c.review_created_at)}</span>
                      {c.resolved_at && <Badge tone="green">Resolved</Badge>}
                    </div>
                    {c.issues.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {c.issues.map((i) => <Badge key={i} tone="red">{ISSUE_LABELS[i] ?? i}</Badge>)}
                      </div>
                    )}
                    {c.text && <p className="mt-2 whitespace-pre-wrap text-sm text-ink-800">{c.text}</p>}
                  </div>
                  {c.resolved_at ? (
                    <Button size="sm" variant="ghost" onClick={() => update.mutate({ id: c.id, resolved: false })}><RotateCcw className="size-4" /> Reopen</Button>
                  ) : (
                    <Button size="sm" variant="secondary" onClick={() => update.mutate({ id: c.id, resolved: true })}><CheckCircle2 className="size-4" /> Mark resolved</Button>
                  )}
                </li>
              ))}
            </ul>
          )}
        {pages > 1 && (
          <nav className="flex items-center justify-between border-t border-ink-100 px-5 py-3" aria-label="Pagination">
            <Button size="sm" variant="secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button>
            <span className="text-sm text-ink-500">Page {page} of {pages}</span>
            <Button size="sm" variant="secondary" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</Button>
          </nav>
        )}
      </Card>
    </>
  );
}

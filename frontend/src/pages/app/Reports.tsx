import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FileText, Table } from "lucide-react";
import { useState } from "react";
import { RangePicker } from "../../components/bits";
import { LockedCard } from "../../components/PlanGate";
import { Alert, Badge, Button, ButtonLink, Card, CardHeader, EmptyState, PageHeader, Skeleton } from "../../components/ui";
import { api, type DateRange } from "../../lib/api";
import { describeRange, formatDateTime, presetRange } from "../../lib/format";
import { useBid, useFeature } from "../../lib/hooks";
import type { Job } from "../../lib/types";

const STATUS_TONE = { pending: "gray", running: "blue", done: "green", failed: "red" } as const;

export default function Reports() {
  const bid = useBid();
  const qc = useQueryClient();
  const [range, setRange] = useState<DateRange>(presetRange(30));
  const canPdf = useFeature("pdf_reports");
  const reports = useQuery({
    enabled: canPdf,
    queryKey: ["reports", bid],
    queryFn: () => api.reports(bid),
    // Poll while a report is being generated.
    refetchInterval: (q) => (q.state.data?.some((j) => j.status === "pending" || j.status === "running") ? 2000 : false),
  });
  const create = useMutation({ mutationFn: () => api.createReport(bid, range), onSuccess: () => qc.invalidateQueries({ queryKey: ["reports", bid] }) });

  return (
    <>
      <PageHeader title="Reports & exports" description="Download your reviews and a printable summary for any period." />
      <Card className="mb-6 p-5">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <p className="mb-2 text-sm font-medium">Period</p>
            <RangePicker value={range} onChange={setRange} />
          </div>
          <div className="flex flex-wrap gap-2">
            <ButtonLink href={api.exportUrl(bid, range)} download><Table className="size-4" /> Download CSV</ButtonLink>
            {canPdf && <Button onClick={() => create.mutate()} loading={create.isPending}><FileText className="size-4" /> Create PDF report</Button>}
          </div>
        </div>
        {canPdf && <p className="mt-3 text-xs text-ink-500">
          The PDF includes review counts, average rating, sentiment, trends, common topics, example quotes and suggested actions.
          Each report states its date range and which data sources it covers (Google, CSV, sample).
        </p>}
        {create.isError && <div className="mt-3"><Alert tone="red">{create.error.message}</Alert></div>}
      </Card>

      {!canPdf ? <LockedCard feature="pdf_reports" /> : <Card>
        <CardHeader title="Recent PDF reports" description="Kept for 30 days" />
        {reports.isPending ? <div className="p-5"><Skeleton className="h-12" /></div>
          : reports.isError ? <div className="p-5"><Alert tone="red">{reports.error.message}</Alert></div>
          : reports.data.length === 0 ? <EmptyState icon={<FileText className="size-5" />} title="No reports yet">Create one above. It takes a few seconds.</EmptyState>
          : <ul className="divide-y divide-ink-100">{reports.data.map((j) => <ReportRow key={j.id} job={j} />)}</ul>}
      </Card>}
    </>
  );
}

function ReportRow({ job }: { job: Job }) {
  const bid = useBid();
  const range = { date_from: job.params.label_from || undefined, date_to: job.params.label_to || undefined };
  return (
    <li className="flex flex-col gap-2 px-5 py-3.5 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <p className="text-sm font-medium">{describeRange(range)}</p>
        <p className="text-xs text-ink-500">
          Requested {formatDateTime(job.created_at)}
          {job.status === "done" && ` · ${job.result.review_count} reviews`}
        </p>
        {job.error && <p className="mt-1 text-xs text-red-700">{job.error}</p>}
      </div>
      <div className="flex items-center gap-2">
        <Badge tone={STATUS_TONE[job.status]}>{job.status === "running" || job.status === "pending" ? "Generating…" : job.status === "done" ? "Ready" : "Failed"}</Badge>
        {job.status === "done" && <ButtonLink size="sm" href={api.reportDownloadUrl(bid, job.id)} download><Download className="size-3.5" /> PDF</ButtonLink>}
      </div>
    </li>
  );
}

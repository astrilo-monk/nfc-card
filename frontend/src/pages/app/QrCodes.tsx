import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, Download, ExternalLink, FileDown, Plus, Printer } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { LimitNote } from "../../components/PlanGate";
import { Alert, Badge, Button, ButtonLink, Card, Input, PageHeader, Select, Skeleton, useToast } from "../../components/ui";
import { api } from "../../lib/api";
import { copyText } from "../../lib/format";
import { useBid, useBusiness, useCan } from "../../lib/hooks";
import type { ReviewLink } from "../../lib/types";

export default function QrCodes() {
  const bid = useBid();
  const canEdit = useCan("manager");
  const maxQr = useBusiness().data?.limits?.max_qr_codes ?? 1;
  const links = useQuery({ queryKey: ["links", bid], queryFn: () => api.links(bid) });

  return (
    <>
      <PageHeader title="QR codes" description="Each QR code opens your review page. Print one for the counter, the bill folder, or each branch." />
      {links.data?.some((l) => !l.google_review_url) && (
        <div className="mb-4"><Alert title="Add your Google review link" action={<Link to="../settings?tab=locations" className="text-sm font-medium underline">Add link</Link>}>
          Without it, customers can't be sent to Google from the QR page.
        </Alert></div>
      )}
      {links.isPending ? <div className="grid gap-6 md:grid-cols-2"><Skeleton className="h-80 rounded-xl" /><Skeleton className="h-80 rounded-xl" /></div>
        : links.isError ? <Alert tone="red">{links.error.message}</Alert> : (
          <div className="grid gap-6 md:grid-cols-2">
            {links.data.map((l) => <LinkCard key={l.id} link={l} canEdit={canEdit} />)}
            {canEdit && (links.data.length < maxQr ? <NewLinkCard />
              : <Card className="flex flex-col justify-center border-2 border-dashed border-ink-200 p-5 shadow-none ring-0">
                  <LimitNote what={maxQr === 1 ? "QR code" : "QR codes"} limit={maxQr} />
                </Card>)}
          </div>
        )}

      <Card className="mt-8 p-5">
        <h2 className="flex items-center gap-2 font-semibold"><Printer className="size-4" /> Printing tips</h2>
        <ul className="mt-3 list-disc space-y-1.5 pl-5 text-sm text-ink-600">
          <li>Download the <b>printable card (PDF)</b>. It's A5, with your shop name and bilingual text. Print it at any print shop.</li>
          <li>Print at least 5 cm wide so older phones scan it easily. Laminate it or put it in a stand near the billing counter.</li>
          <li>Scan the printed code with your own phone before putting it out.</li>
          <li>Use a separate QR code for each branch or spot (e.g. “Counter”, “Bill folder”) to see which one customers use.</li>
          <li>Don't offer discounts or gifts in exchange for reviews. Google's policies prohibit incentivised reviews.</li>
        </ul>
      </Card>
    </>
  );
}

function LinkCard({ link, canEdit }: { link: ReviewLink; canEdit: boolean }) {
  const bid = useBid();
  const qc = useQueryClient();
  const toast = useToast();
  const toggle = useMutation({
    mutationFn: () => api.updateLink(bid, link.id, { is_active: !link.is_active }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["links", bid] }),
  });
  return (
    <Card className="flex flex-col">
      <div className="flex items-start justify-between gap-3 border-b border-ink-100 px-5 py-4">
        <div className="min-w-0">
          <p className="font-semibold">{link.label}</p>
          <p className="text-sm text-ink-500">{link.location_name}</p>
        </div>
        {link.is_active ? <Badge tone="green">Active</Badge> : <Badge tone="red">Disabled</Badge>}
      </div>
      <div className="flex flex-1 flex-col items-center gap-4 p-5 sm:flex-row sm:items-start">
        <img src={api.qrUrl(bid, link.id)} alt={`QR code for ${link.label}`} width={160} height={160}
          className={`size-40 rounded-lg ring-1 ring-ink-200 ${link.is_active ? "" : "opacity-30"}`} />
        <div className="min-w-0 flex-1 space-y-3">
          <div className="flex items-center gap-1 rounded-lg bg-ink-50 py-1 pl-3 pr-1 text-sm">
            <span className="truncate text-ink-700">{link.url}</span>
            <Button size="sm" variant="ghost" aria-label="Copy link" onClick={async () => (await copyText(link.url)) && toast("success", "Link copied")}><Copy className="size-3.5" /></Button>
          </div>
          <dl className="grid grid-cols-3 gap-2 text-center text-xs text-ink-500">
            <div><dd className="text-lg font-semibold tabular-nums text-ink-900">{link.scan_count}</dd><dt>opens</dt></div>
            <div><dd className="text-lg font-semibold tabular-nums text-ink-900">{link.draft_count}</dd><dt>AI drafts</dt></div>
            <div><dd className="text-lg font-semibold tabular-nums text-ink-900">{link.google_click_count}</dd><dt>to Google</dt></div>
          </dl>
          <div className="flex flex-wrap gap-2">
            <ButtonLink size="sm" variant="primary" href={api.qrUrl(bid, link.id, "pdf")} download><FileDown className="size-3.5" /> Printable card</ButtonLink>
            <ButtonLink size="sm" href={api.qrUrl(bid, link.id, "png")} download={`qr-${link.slug}.png`}><Download className="size-3.5" /> PNG</ButtonLink>
            <ButtonLink size="sm" href={api.qrUrl(bid, link.id, "svg")} download><Download className="size-3.5" /> SVG</ButtonLink>
            <ButtonLink size="sm" variant="ghost" href={link.url} target="_blank" rel="noopener noreferrer"><ExternalLink className="size-3.5" /> Preview</ButtonLink>
          </div>
        </div>
      </div>
      {canEdit && (
        <div className="border-t border-ink-100 px-5 py-3">
          <Button size="sm" variant={link.is_active ? "ghost" : "secondary"} onClick={() => toggle.mutate()} loading={toggle.isPending}>
            {link.is_active ? "Disable this QR code" : "Re-enable"}
          </Button>
        </div>
      )}
    </Card>
  );
}

function NewLinkCard() {
  const bid = useBid();
  const qc = useQueryClient();
  const locations = useQuery({ queryKey: ["locations", bid], queryFn: () => api.locations(bid) });
  const [label, setLabel] = useState("");
  const [loc, setLoc] = useState("");
  const create = useMutation({
    mutationFn: () => api.createLink(bid, loc || locations.data![0].id, label),
    onSuccess: () => { setLabel(""); qc.invalidateQueries({ queryKey: ["links", bid] }); },
  });
  return (
    <Card className="flex flex-col justify-center border-2 border-dashed border-ink-200 p-5 shadow-none ring-0">
      <p className="flex items-center gap-2 font-semibold"><Plus className="size-4" /> New QR code</p>
      <p className="mt-1 text-sm text-ink-500">E.g. one for the bill folder and one for the counter.</p>
      <form className="mt-4 space-y-2" onSubmit={(e) => { e.preventDefault(); create.mutate(); }}>
        <Input aria-label="QR code label" required maxLength={80} placeholder="Label, e.g. Bill folder" value={label} onChange={(e) => setLabel(e.target.value)} />
        {locations.data && locations.data.length > 1 && (
          <Select aria-label="Location" value={loc} onChange={(e) => setLoc(e.target.value)}>
            {locations.data.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
          </Select>
        )}
        {create.isError && <Alert tone="red">{create.error.message}</Alert>}
        <Button type="submit" variant="secondary" loading={create.isPending} disabled={!locations.data}>Create QR code</Button>
      </form>
    </Card>
  );
}

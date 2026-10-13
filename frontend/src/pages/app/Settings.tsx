import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Link2, RefreshCw, Trash2, Upload } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { GoogleUrlHelp } from "../../components/GoogleUrlHelp";
import { LimitNote, LockedCard } from "../../components/PlanGate";
import { Alert, Badge, Button, Card, CardHeader, cx, Field, Input, PageHeader, Select, Skeleton, Spinner, Textarea, useToast } from "../../components/ui";
import { api } from "../../lib/api";
import { formatDateTime } from "../../lib/format";
import { useBid, useBusiness, useCan, useFeature, useMe } from "../../lib/hooks";
import type { Business, GoogleLocation, ImportResult, Job, Location } from "../../lib/types";

const TABS = [
  { id: "profile", label: "Business profile" },
  { id: "locations", label: "Locations & review links" },
  { id: "google", label: "Google Business Profile" },
  { id: "import", label: "Import reviews" },
  { id: "ai", label: "AI preferences" },
  { id: "account", label: "My account" },
] as const;

export default function Settings() {
  const [sp, setSp] = useSearchParams();
  const tab = sp.get("tab") ?? "profile";
  const hasGoogle = useFeature("google_reviews");
  return (
    <>
      <PageHeader title="Settings" />
      <div className="grid gap-6 lg:grid-cols-[13rem_1fr]">
        {/* Phones: a sideways-scrolling row that fades at the edge, so it's clear there's more. */}
        <nav aria-label="Settings sections" className="-mx-4 flex gap-1 overflow-x-auto px-4 pb-1 [mask-image:linear-gradient(90deg,#000_85%,transparent)] sm:mx-0 sm:px-0 lg:flex-col lg:overflow-visible lg:[mask-image:none]">
          {TABS.map((t) => (
            <button key={t.id} onClick={() => setSp({ tab: t.id }, { replace: true })} aria-current={tab === t.id ? "page" : undefined}
              className={cx("shrink-0 whitespace-nowrap rounded-[10px] px-3 py-2 text-left text-sm font-medium transition-colors",
                tab === t.id ? "bg-white text-ink-900 shadow-card ring-1 ring-ink-200" : "text-ink-600 hover:bg-ink-100 hover:text-ink-900")}>
              {t.label}
            </button>
          ))}
        </nav>
        <div className="min-w-0 space-y-6">
          {tab === "profile" && <ProfileTab />}
          {tab === "locations" && <LocationsTab />}
          {tab === "google" && (hasGoogle ? <GoogleTab /> : <LockedCard feature="google_reviews" />)}
          {tab === "import" && <ImportTab />}
          {tab === "ai" && <AiTab />}
          {tab === "account" && <AccountTab />}
        </div>
      </div>
    </>
  );
}

function useBusinessSave() {
  const bid = useBid();
  const qc = useQueryClient();
  const toast = useToast();
  return useMutation({
    mutationFn: (body: Partial<Business>) => api.updateBusiness(bid, body),
    onSuccess: (b) => {
      qc.setQueryData(["business", bid], b);
      qc.invalidateQueries({ queryKey: ["businesses"] });
      toast("success", "Saved");
    },
    onError: (e) => toast("error", e.message),
  });
}

function Section({ title, description, children, footer }: { title: string; description?: ReactNode; children: ReactNode; footer?: ReactNode }) {
  return (
    <Card>
      <CardHeader title={title} description={description} />
      <div className="space-y-5 p-5 sm:p-6">{children}</div>
      {footer && <div className="flex justify-end gap-2 rounded-b-2xl border-t border-ink-100 bg-ink-50/60 px-5 py-3 sm:px-6">{footer}</div>}
    </Card>
  );
}

// --- Profile & branding -----------------------------------------------------------------------------

function ProfileTab() {
  const business = useBusiness().data!;
  const canEdit = useCan("manager");
  const isOwner = useCan("owner");
  const me = useMe().data;
  const canDelete = isOwner && (!me?.is_admin || me.is_main_admin);
  const save = useBusinessSave();
  const [f, setF] = useState(business);
  useEffect(() => setF(business), [business]);
  const set = (k: keyof Business) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value });
  const fields = ["name", "category", "phone", "email", "website", "address", "welcome_message", "brand_color"] as const;
  const dirty = fields.some((k) => f[k] !== business[k]);

  return (
    <>
      <form onSubmit={(e) => { e.preventDefault(); save.mutate(Object.fromEntries(fields.map((k) => [k, f[k]]))); }}>
        <Section title="Business profile" description="Shown on your customer review page and in reports."
          footer={canEdit && <Button type="submit" disabled={!dirty} loading={save.isPending}>Save changes</Button>}>
          <fieldset disabled={!canEdit} className="grid gap-5 sm:grid-cols-2">
            <Field label="Business name">{(id) => <Input id={id} required maxLength={120} value={f.name} onChange={set("name")} />}</Field>
            <Field label="Category">{(id) => <Input id={id} maxLength={80} value={f.category} onChange={set("category")} />}</Field>
            <Field label="Phone">{(id) => <Input id={id} type="tel" maxLength={40} value={f.phone} onChange={set("phone")} />}</Field>
            <Field label="Email">{(id) => <Input id={id} type="email" maxLength={320} value={f.email} onChange={set("email")} />}</Field>
            <Field label="Website">{(id) => <Input id={id} type="url" maxLength={300} value={f.website} onChange={set("website")} placeholder="https://" />}</Field>
            <Field label="Address">{(id) => <Input id={id} maxLength={300} value={f.address} onChange={set("address")} />}</Field>
            <div className="sm:col-span-2">
              <Field label="Welcome message on review page" hint="Optional. Keep it neutral: don't ask only for positive reviews.">
                {(id) => <Textarea id={id} rows={2} maxLength={200} value={f.welcome_message} onChange={set("welcome_message")} placeholder="Thanks for visiting! We'd love to hear about your experience." />}
              </Field>
            </div>
            <Field label="Brand colour">
              {(id) => (
                <div className="flex items-center gap-3">
                  <input id={id} type="color" value={f.brand_color} onChange={set("brand_color")} className="h-10 w-14 cursor-pointer rounded-lg border-0 bg-transparent" />
                  <span className="font-mono text-sm text-ink-600">{f.brand_color}</span>
                </div>
              )}
            </Field>
          </fieldset>
        </Section>
      </form>
      <LogoSection />
      {canDelete && <DangerZone />}
    </>
  );
}

function LogoSection() {
  const bid = useBid();
  const business = useBusiness().data!;
  const canEdit = useCan("manager");
  const qc = useQueryClient();
  const toast = useToast();
  const onDone = (b: Business) => qc.setQueryData(["business", bid], b);
  const upload = useMutation({ mutationFn: (file: File) => api.uploadLogo(bid, file), onSuccess: onDone, onError: (e) => toast("error", e.message) });
  const remove = useMutation({ mutationFn: () => api.deleteLogo(bid), onSuccess: onDone });
  return (
    <Section title="Logo" description="PNG, JPEG or WebP, up to 512 KB. Square images look best.">
      <div className="flex items-center gap-4">
        {business.logo_url ? <img src={business.logo_url} alt="Current logo" className="size-16 rounded-xl object-cover ring-1 ring-ink-200" />
          : <div className="grid size-16 place-items-center rounded-xl bg-ink-100 text-xs text-ink-400">No logo</div>}
        {canEdit && (
          <div className="flex gap-2">
            <label className="inline-flex h-10 cursor-pointer items-center gap-2 rounded-[10px] bg-white px-4 text-sm font-semibold shadow-card ring-1 ring-inset ring-ink-200 hover:bg-ink-50 has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-brand-600">
              <Upload className="size-4" /> {upload.isPending ? "Uploading…" : "Upload"}
              <input type="file" accept="image/png,image/jpeg,image/webp" className="sr-only"
                onChange={(e) => { const file = e.target.files?.[0]; if (file) upload.mutate(file); e.target.value = ""; }} />
            </label>
            {business.logo_url && <Button variant="ghost" onClick={() => remove.mutate()} loading={remove.isPending}>Remove</Button>}
          </div>
        )}
      </div>
    </Section>
  );
}

function DangerZone() {
  const bid = useBid();
  const business = useBusiness().data!;
  const nav = useNavigate();
  const qc = useQueryClient();
  const del = useMutation({ mutationFn: () => api.deleteBusiness(bid), onSuccess: () => { qc.clear(); nav("/app", { replace: true }); } });
  return (
    <Card className="ring-red-200">
      <CardHeader title="Delete business" description="Permanently deletes this business, its reviews, QR codes, feedback and reports. This cannot be undone." />
      <div className="p-5">
        <Button variant="danger" loading={del.isPending} onClick={() => {
          if (window.prompt(`Type the business name to confirm: ${business.name}`) === business.name) del.mutate();
        }}><Trash2 className="size-4" /> Delete {business.name}</Button>
      </div>
    </Card>
  );
}

// --- Locations ---------------------------------------------------------------------------------------------

function LocationsTab() {
  const bid = useBid();
  const canEdit = useCan("manager");
  const maxLocations = useBusiness().data?.limits?.max_locations ?? 1;
  const qc = useQueryClient();
  const locations = useQuery({ queryKey: ["locations", bid], queryFn: () => api.locations(bid) });
  const [name, setName] = useState("");
  const add = useMutation({
    mutationFn: () => api.createLocation(bid, { name }),
    onSuccess: () => { setName(""); qc.invalidateQueries({ queryKey: ["locations", bid] }); qc.invalidateQueries({ queryKey: ["links", bid] }); },
  });
  if (locations.isPending) return <Spinner />;
  if (locations.isError) return <Alert tone="red">{locations.error.message}</Alert>;
  return (
    <>
      {locations.data.map((l) => <LocationForm key={l.id} loc={l} canEdit={canEdit} />)}
      {canEdit && locations.data.length >= maxLocations && (
        <Section title="Add a branch"><LimitNote what={maxLocations === 1 ? "branch" : "branches"} limit={maxLocations} /></Section>
      )}
      {canEdit && locations.data.length < maxLocations && (
        <Section title="Add a branch" description="Each branch gets its own review link and QR code.">
          <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
            <Input aria-label="Branch name" required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Salt Lake branch" />
            <Button type="submit" variant="secondary" loading={add.isPending}>Add</Button>
          </form>
          {add.isError && <Alert tone="red">{add.error.message}</Alert>}
        </Section>
      )}
    </>
  );
}

function LocationForm({ loc, canEdit }: { loc: Location; canEdit: boolean }) {
  const bid = useBid();
  const qc = useQueryClient();
  const toast = useToast();
  const [f, setF] = useState(loc);
  useEffect(() => setF(loc), [loc]);
  const save = useMutation({
    mutationFn: () => api.updateLocation(bid, loc.id, { name: f.name, address: f.address, google_review_url: f.google_review_url }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["locations", bid] }); qc.invalidateQueries({ queryKey: ["links", bid] }); toast("success", "Location saved"); },
  });
  const dirty = f.name !== loc.name || f.address !== loc.address || f.google_review_url !== loc.google_review_url;
  return (
    <form onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
      <Section title={loc.name} description={loc.google_location_name ? <Badge tone="blue">Linked to Google</Badge> : undefined}
        footer={canEdit && <Button type="submit" disabled={!dirty} loading={save.isPending}>Save</Button>}>
        <fieldset disabled={!canEdit} className="space-y-5">
          <div className="grid gap-5 sm:grid-cols-2">
            <Field label="Name">{(id) => <Input id={id} required maxLength={120} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />}</Field>
            <Field label="Address">{(id) => <Input id={id} maxLength={300} value={f.address} onChange={(e) => setF({ ...f, address: e.target.value })} />}</Field>
          </div>
          <Field label="Google review link" hint={<GoogleUrlHelp />} error={save.isError ? save.error.message : undefined}>
            {(id) => <Input id={id} type="url" maxLength={500} value={f.google_review_url} onChange={(e) => setF({ ...f, google_review_url: e.target.value })} placeholder="https://g.page/r/…/review" />}
          </Field>
          {f.google_review_url && !dirty && (
            <a href={f.google_review_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-sm font-medium text-brand-700 hover:underline">
              <Link2 className="size-3.5" /> Test this link
            </a>
          )}
        </fieldset>
      </Section>
    </form>
  );
}

// --- Google -----------------------------------------------------------------------------------------------------

function GoogleTab() {
  const bid = useBid();
  const [sp] = useSearchParams();
  const qc = useQueryClient();
  const toast = useToast();
  const isOwner = useCan("owner");
  const canEdit = useCan("manager");
  const status = useQuery({ queryKey: ["google", bid], queryFn: () => api.googleStatus(bid) });
  const connect = useMutation({ mutationFn: () => api.googleConnect(bid), onSuccess: (d) => window.location.assign(d.auth_url), onError: (e) => toast("error", e.message) });
  const disconnect = useMutation({ mutationFn: () => api.googleDisconnect(bid), onSuccess: () => qc.invalidateQueries({ queryKey: ["google", bid] }) });
  const result = sp.get("google");

  if (status.isPending) return <Spinner />;
  if (status.isError) return <Alert tone="red">{status.error.message}</Alert>;
  const s = status.data;

  return (
    <>
      {result === "connected" && <Alert tone="green" title="Google connected">Now link your shop to its Google location below, then sync reviews.</Alert>}
      {result === "error" && <Alert tone="red" title="Couldn't connect Google">{sp.get("message")}</Alert>}
      {result === "cancelled" && <Alert tone="amber">Google connection was cancelled.</Alert>}

      <Section title="Google Business Profile"
        description="Connect to sync your Google reviews automatically and publish replies from here. You must be an owner or manager of the profile on Google.">
        {!s.configured ? (
          <Alert tone="blue" title="Google integration isn't set up on this server">
            The administrator needs to add Google OAuth credentials and get Business Profile API access approved by Google
            (see docs/GOOGLE_SETUP.md). Meanwhile you can paste your review link under <b>Locations</b> and import reviews from CSV.
          </Alert>
        ) : s.status === "not_connected" ? (
          <div className="space-y-3">
            <p className="text-sm text-ink-600">Not every Google account has API access. If connecting fails, you can still use your review link and CSV import.</p>
            {isOwner ? <Button onClick={() => connect.mutate()} loading={connect.isPending}>Connect Google</Button> : <p className="text-sm text-ink-500">Only the business owner can connect Google.</p>}
          </div>
        ) : (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              {s.status === "active" ? <Badge tone="green"><CheckCircle2 className="size-3" /> Connected</Badge> : <Badge tone="red">Needs reconnecting</Badge>}
              <span className="text-sm text-ink-600">{s.google_email}</span>
            </div>
            {s.status !== "active" && <Alert tone="red">{s.last_error || "Access expired or was revoked."}</Alert>}
            {isOwner && (
              <div className="flex flex-wrap gap-2">
                {s.status !== "active" && <Button onClick={() => connect.mutate()} loading={connect.isPending}>Reconnect Google</Button>}
                <Button variant="danger" loading={disconnect.isPending} onClick={() => window.confirm("Disconnect Google? Synced reviews stay, but syncing and publishing stop.") && disconnect.mutate()}>Disconnect</Button>
              </div>
            )}
          </div>
        )}
      </Section>
      {s.configured && s.status === "active" && canEdit && <GoogleLocations />}
    </>
  );
}

function GoogleLocations() {
  const bid = useBid();
  const qc = useQueryClient();
  const toast = useToast();
  const [load, setLoad] = useState(false);
  const [jobId, setJobId] = useState<string | null>(null);
  const local = useQuery({ queryKey: ["locations", bid], queryFn: () => api.locations(bid) });
  const remote = useQuery({ queryKey: ["google-locations", bid], queryFn: () => api.googleLocations(bid), enabled: load, retry: false });
  const link = useMutation({
    mutationFn: ({ locId, g }: { locId: string; g: GoogleLocation }) => api.linkGoogleLocation(bid, locId, g),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["locations", bid] }); qc.invalidateQueries({ queryKey: ["google", bid] }); toast("success", "Location linked"); },
    onError: (e) => toast("error", e.message),
  });
  const unlink = useMutation({ mutationFn: (locId: string) => api.unlinkGoogleLocation(bid, locId), onSuccess: () => qc.invalidateQueries({ queryKey: ["locations", bid] }) });
  const sync = useMutation({ mutationFn: () => api.googleSync(bid), onSuccess: (j) => setJobId(j.id), onError: (e) => toast("error", e.message) });
  const job = useQuery({
    queryKey: ["job", bid, jobId], queryFn: () => api.job(bid, jobId!), enabled: !!jobId,
    refetchInterval: (q) => (q.state.data && ["done", "failed"].includes(q.state.data.status) ? false : 1500),
  });
  useEffect(() => {
    if (job.data?.status === "done") qc.invalidateQueries({ predicate: (q) => ["reviews", "overview", "locations"].includes(q.queryKey[0] as string) });
  }, [job.data?.status, qc]);
  const linked = local.data?.filter((l) => l.google_location_name) ?? [];

  return (
    <Section title="Locations & sync" description="Link each of your branches to its Google location, then sync reviews.">
      {local.data?.map((l) => (
        <div key={l.id} className="flex flex-col gap-2 rounded-lg p-3 ring-1 ring-ink-200 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="text-sm font-medium">{l.name}</p>
            <p className="text-xs text-ink-500">{l.google_location_name ? `Linked · last synced ${formatDateTime(l.last_synced_at)}` : "Not linked to Google"}</p>
          </div>
          {l.google_location_name ? (
            <Button size="sm" variant="ghost" onClick={() => unlink.mutate(l.id)}>Unlink</Button>
          ) : remote.data ? (
            <Select aria-label={`Google location for ${l.name}`} className="sm:w-72" defaultValue=""
              onChange={(e) => { const g = remote.data!.find((x) => x.location_name === e.target.value); if (g) link.mutate({ locId: l.id, g }); }}>
              <option value="" disabled>Choose Google location…</option>
              {remote.data.map((g) => <option key={g.location_name} value={g.location_name}>{g.title}{g.address ? ` · ${g.address}` : ""}</option>)}
            </Select>
          ) : null}
        </div>
      ))}
      {!remote.data && <Button variant="secondary" onClick={() => setLoad(true)} loading={remote.isFetching}>Find my Google locations</Button>}
      {remote.isError && <Alert tone="red">{remote.error.message}</Alert>}
      {remote.data?.length === 0 && <Alert>No locations were found for this Google account.</Alert>}
      {linked.length > 0 && (
        <div className="space-y-3 border-t border-ink-100 pt-4">
          <Button onClick={() => sync.mutate()} loading={sync.isPending || (!!job.data && !["done", "failed"].includes(job.data.status))}>
            <RefreshCw className="size-4" /> Sync reviews now
          </Button>
          {job.data && <SyncResult job={job.data} />}
          <p className="text-xs text-ink-500">Reviews are matched by Google's review ID, so syncing again never creates duplicates.</p>
        </div>
      )}
    </Section>
  );
}

function SyncResult({ job }: { job: Job }) {
  if (job.status === "failed") return <Alert tone="red" title="Sync failed">{job.error}</Alert>;
  if (job.status !== "done") return <p className="text-sm text-ink-500">Syncing…</p>;
  return <Alert tone="green">Synced {job.result.locations} location(s): {job.result.created} new, {job.result.updated} updated, {job.result.unchanged} unchanged.</Alert>;
}

// --- Import ------------------------------------------------------------------------------------------------------------

function ImportTab() {
  const bid = useBid();
  const qc = useQueryClient();
  const canEdit = useCan("manager");
  const locations = useQuery({ queryKey: ["locations", bid], queryFn: () => api.locations(bid) });
  const [loc, setLoc] = useState("");
  const [result, setResult] = useState<ImportResult | null>(null);
  const invalidate = () => qc.invalidateQueries({ predicate: (q) => ["reviews", "overview", "themes"].includes(q.queryKey[0] as string) });
  const upload = useMutation({ mutationFn: (file: File) => api.importCsv(bid, file, loc || undefined), onSuccess: (r) => { setResult(r); invalidate(); } });
  const loadSample = useMutation({ mutationFn: () => api.loadSample(bid), onSuccess: invalidate });
  const removeSample = useMutation({ mutationFn: () => api.removeSample(bid), onSuccess: invalidate });
  if (!canEdit) return <Alert>Only owners and managers can import reviews.</Alert>;

  return (
    <>
      <Section title="Import reviews from CSV" description="Use this if Google API access isn't available. Imported reviews are labelled “CSV import” everywhere.">
        {locations.data && locations.data.length > 1 && (
          <Field label="Branch">{(id) => (
            <Select id={id} value={loc} onChange={(e) => setLoc(e.target.value)}>
              {locations.data.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
            </Select>
          )}</Field>
        )}
        <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-ink-200 px-6 py-8 text-center hover:bg-ink-50 has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-brand-600">
          <Upload className="size-6 text-ink-400" />
          <span className="mt-2 text-sm font-medium">{upload.isPending ? "Importing…" : "Choose a CSV file"}</span>
          <span className="mt-1 text-xs text-ink-500">UTF-8, up to 5 MB / 20,000 rows</span>
          <input type="file" accept=".csv,text/csv" className="sr-only" disabled={upload.isPending}
            onChange={(e) => { const f = e.target.files?.[0]; if (f) upload.mutate(f); e.target.value = ""; }} />
        </label>
        {upload.isError && <Alert tone="red">{upload.error.message}</Alert>}
        {result && (
          <Alert tone={result.error_count ? "amber" : "green"} title={`${result.created} added, ${result.updated} updated, ${result.unchanged} already present`}>
            {result.error_count > 0 && <>{result.error_count} row(s) skipped:<ul className="mt-1 list-disc pl-5">{result.errors.map((e) => <li key={e}>{e}</li>)}</ul></>}
          </Alert>
        )}
        <details className="text-sm text-ink-600">
          <summary className="cursor-pointer font-medium text-ink-800">CSV format</summary>
          <p className="mt-2">First row must be headers. Required: <code>rating</code> (1–5 or ONE…FIVE) and <code>date</code> (YYYY-MM-DD or DD/MM/YYYY).
            Optional: <code>text</code>, <code>author</code>, <code>review_id</code>, <code>reply</code>. Common alternatives like “stars” or “comment” are recognised.
            Re-importing the same file won't create duplicates.</p>
          <pre className="mt-2 overflow-x-auto rounded-lg bg-ink-50 p-3 text-xs">review_id,rating,date,author,text,reply{"\n"}abc1,5,2025-03-01,Asha,Very helpful staff,Thank you!</pre>
        </details>
      </Section>
      <Section title="Sample data" description="Load demo reviews to explore the dashboard. They're labelled “Sample data” in every view and report.">
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" onClick={() => loadSample.mutate()} loading={loadSample.isPending}>Load sample reviews</Button>
          <Button variant="danger" onClick={() => removeSample.mutate()} loading={removeSample.isPending}>Remove all sample reviews</Button>
        </div>
        {removeSample.isSuccess && <Alert tone="green">Sample reviews removed.</Alert>}
      </Section>
    </>
  );
}

// --- AI preferences ---------------------------------------------------------------------------------------------------

function AiTab() {
  const bid = useBid();
  const business = useBusiness().data!;
  const canEdit = useCan("manager");
  const save = useBusinessSave();
  const usage = useQuery({ queryKey: ["usage", bid], queryFn: () => api.usage(bid) });
  const KIND = { review_draft: "Customer review drafts", owner_reply: "Reply drafts", insights: "Insights" } as Record<string, string>;
  return (
    <>
      <Section title="AI preferences" description="Defaults for the customer page and reply drafts. Customers can change language and style themselves.">
        <fieldset disabled={!canEdit} className="grid gap-5 sm:grid-cols-3">
          <Field label="Customer page language">{(id) => (
            <Select id={id} value={business.default_language} onChange={(e) => save.mutate({ default_language: e.target.value as Business["default_language"] })}>
              <option value="en">English</option><option value="hi">Hindi</option><option value="bn">Bengali</option>
            </Select>
          )}</Field>
          <Field label="Customer draft style">{(id) => (
            <Select id={id} value={business.default_tone} onChange={(e) => save.mutate({ default_tone: e.target.value as Business["default_tone"] })}>
              <option value="natural">Natural</option><option value="concise">Short</option><option value="detailed">Detailed</option><option value="professional">Formal</option>
            </Select>
          )}</Field>
          <Field label="Reply tone">{(id) => (
            <Select id={id} value={business.reply_tone} onChange={(e) => save.mutate({ reply_tone: e.target.value as Business["reply_tone"] })}>
              <option value="professional">Professional</option><option value="natural">Warm</option><option value="concise">Short</option><option value="detailed">Detailed</option>
            </Select>
          )}</Field>
        </fieldset>
        <p className="text-xs text-ink-500">AI only reworks what the customer wrote. It never adds products, prices or events, and never posts anything on its own.</p>
      </Section>
      <Section title="AI usage" description="Requests across customer drafts, reply drafts and insights.">
        {usage.isPending ? <Skeleton className="h-20" /> : usage.data && (
          <>
            <div>
              <div className="flex justify-between text-sm"><span>Today</span><span className="tabular-nums">{usage.data.today} / {usage.data.daily_limit}</span></div>
              <div className="mt-2 h-2 rounded-full bg-ink-100"><div className="h-full rounded-full bg-brand-600" style={{ width: `${Math.min(100, (100 * usage.data.today) / usage.data.daily_limit)}%` }} /></div>
              <p className="mt-1.5 text-xs text-ink-500">Plan: {usage.data.plan}. Resets at midnight UTC.</p>
            </div>
            <table className="w-full text-sm">
              <caption className="mb-2 text-left text-xs font-medium text-ink-500">Last 30 days</caption>
              <thead><tr className="text-left text-xs text-ink-500"><th className="pb-1 font-medium">Feature</th><th className="pb-1 font-medium">Result</th><th className="pb-1 text-right font-medium">Requests</th></tr></thead>
              <tbody className="divide-y divide-ink-100">
                {usage.data.last_30_days.length === 0 && <tr><td colSpan={3} className="py-2 text-ink-500">No AI usage yet.</td></tr>}
                {usage.data.last_30_days.map((u) => (
                  <tr key={u.kind + u.success}><td className="py-2">{KIND[u.kind] ?? u.kind}</td><td>{u.success ? "OK" : "Failed"}</td><td className="text-right tabular-nums">{u.requests}</td></tr>
                ))}
              </tbody>
            </table>
          </>
        )}
      </Section>
    </>
  );
}

// --- Account ------------------------------------------------------------------------------------------------------------------

function AccountTab() {
  const me = useMe().data!;
  const qc = useQueryClient();
  const toast = useToast();
  const [name, setName] = useState(me.name);
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const rename = useMutation({ mutationFn: () => api.updateMe(name), onSuccess: (u) => { qc.setQueryData(["me"], u); toast("success", "Saved"); } });
  const pw = useMutation({ mutationFn: () => api.changePassword(current, next), onSuccess: () => { setCurrent(""); setNext(""); toast("success", "Password changed. Other devices were signed out."); } });
  return (
    <>
      <form onSubmit={(e) => { e.preventDefault(); rename.mutate(); }}>
        <Section title="Profile" footer={<Button type="submit" disabled={name === me.name} loading={rename.isPending}>Save</Button>}>
          <Field label="Name">{(id) => <Input id={id} required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} />}</Field>
          <Field label="Email">{(id) => <Input id={id} value={me.email} disabled />}</Field>
        </Section>
      </form>
      <form onSubmit={(e) => { e.preventDefault(); pw.mutate(); }}>
        <Section title="Change password" footer={<Button type="submit" loading={pw.isPending} disabled={!current || next.length < 8}>Change password</Button>}>
          <Field label="Current password">{(id) => <Input id={id} type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} />}</Field>
          <Field label="New password" hint="At least 8 characters.">{(id) => <Input id={id} type="password" autoComplete="new-password" minLength={8} value={next} onChange={(e) => setNext(e.target.value)} />}</Field>
          {pw.isError && <Alert tone="red">{pw.error.message}</Alert>}
        </Section>
      </form>
    </>
  );
}

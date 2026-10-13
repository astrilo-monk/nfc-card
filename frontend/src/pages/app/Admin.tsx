import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BarChart3, ChevronDown, Copy, KeyRound, LogOut, Pause, Play, Plus, Power, QrCode, Settings, ShieldCheck, Trash2, UserPlus } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Logo } from "../../components/Logo";
import { Alert, Badge, Button, Card, CardHeader, EmptyState, Field, Input, PageHeader, Select, Skeleton, useToast } from "../../components/ui";
import { api } from "../../lib/api";
import { copyText, formatDate, formatDateTime } from "../../lib/format";
import { useMe } from "../../lib/hooks";
import type { AdminBusiness, AdminBusinessIn, Lang, Partner, PlanId, PlanInfo } from "../../lib/types";

// Only admins (you and partners) can change a shop's plan; the server refuses it for shop logins.
const PLAN_RANK: Record<PlanId, number> = { starter: 1, growth: 2, pro: 3 };
const FEATURE_LABEL: Record<string, string> = {
  google_reviews: "Google reviews", insights: "Insights", pdf_reports: "PDF reports", scan_funnel: "Scan tracking", review_replies: "Review replies",
};

const usePlans = () => useQuery({ queryKey: ["admin-plans"], queryFn: api.adminPlans, staleTime: Infinity });

function planLine(p: PlanInfo) {
  const extras = p.features.map((f) => FEATURE_LABEL[f] ?? f);
  const branches = `${p.max_locations} branch${p.max_locations === 1 ? "" : "es"}`;
  const qr = `${p.max_qr_codes} QR code${p.max_qr_codes === 1 ? "" : "s"}`;
  return [branches, qr, ...extras].join(" · ");
}

function PlanSelect({ id, value, onChange, disabled, compact }: { id?: string; value: PlanId; onChange: (p: PlanId) => void; disabled?: boolean; compact?: boolean }) {
  const plans = usePlans();
  const options = plans.data ?? (["starter", "growth", "pro"] as PlanId[]).map((p) => ({ id: p, label: p[0].toUpperCase() + p.slice(1) }) as PlanInfo);
  return (
    <Select id={id} aria-label="Plan" value={value} disabled={disabled} onChange={(e) => onChange(e.target.value as PlanId)}
      className={compact ? "!h-8 w-auto py-0 text-[13px] font-semibold" : undefined}>
      {options.map((p) => <option key={p.id} value={p.id}>{compact ? `Plan: ${p.label}` : p.label}</option>)}
    </Select>
  );
}

export const randomPassword = () => {
  const chars = "abcdefghjkmnpqrstuvwxyz23456789";
  return Array.from(crypto.getRandomValues(new Uint32Array(10)), (n) => chars[n % chars.length]).join("");
};

export default function Admin() {
  const qc = useQueryClient();
  const nav = useNavigate();
  const list = useQuery({ queryKey: ["admin-businesses"], queryFn: api.adminBusinesses });
  const [creating, setCreating] = useState(false);
  const logout = useMutation({ mutationFn: api.logout, onSettled: () => { qc.clear(); nav("/login", { replace: true }); } });
  const isMainAdmin = !!useMe().data?.is_main_admin;

  return (
    <div className="min-h-dvh bg-ink-50">
      <header className="bg-brand-950 text-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-4 py-3 sm:px-6">
          <span className="flex items-center gap-3"><Logo onDark /> <span className="rounded-full bg-star/15 px-2.5 py-0.5 text-xs font-semibold text-star ring-1 ring-inset ring-star/30">Admin</span></span>
          <button onClick={() => logout.mutate()} className="flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-sm text-white/70 hover:bg-white/10 hover:text-white">
            <LogOut className="size-4" aria-hidden /> Sign out
          </button>
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-8 sm:px-6 sm:py-10">
        <PageHeader title="Businesses" description="Every shop you rent ReviewPilot to. Clients only see their own reviews, insights, complaints and reports."
          actions={!creating && <Button onClick={() => setCreating(true)}><Plus className="size-4" /> New business</Button>} />
        {creating && <NewBusiness onDone={() => setCreating(false)} />}
        {list.isPending ? <Skeleton className="h-40 rounded-xl" /> : list.isError ? <Alert tone="red">{list.error.message}</Alert>
          : list.data.length === 0 && !creating ? (
            <Card><EmptyState title="No businesses yet" action={<Button onClick={() => setCreating(true)}><Plus className="size-4" /> New business</Button>}>
              Create one: you'll get its QR code and a login for the shop owner.
            </EmptyState></Card>
          ) : (
            <div className="space-y-4">{list.data.map((b) => <BusinessCard key={b.id} b={b} />)}</div>
          )}
        {isMainAdmin && <Partners />}
      </main>
    </div>
  );
}

function NewBusiness({ onDone }: { onDone: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [f, setF] = useState<AdminBusinessIn>({ name: "", category: "", phone: "", address: "", google_review_url: "",
    default_language: "en", client_username: "", client_password: randomPassword(), plan: "starter" });
  const plans = usePlans();
  const chosen = plans.data?.find((p) => p.id === f.plan);
  const set = (k: keyof AdminBusinessIn) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value });
  const create = useMutation({
    mutationFn: () => api.adminCreateBusiness(f),
    onSuccess: async () => {
      await copyText(`Login: ${window.location.origin}/login\nUsername: ${f.client_username}\nPassword: ${f.client_password}`);
      toast("success", "Business created. Login details copied. Send them to the owner.");
      qc.invalidateQueries({ queryKey: ["admin-businesses"] });
      onDone();
    },
  });
  const submit = (e: FormEvent) => { e.preventDefault(); create.mutate(); };
  return (
    <Card className="mb-6">
      <CardHeader title="New business" description="Creates the shop, its QR code and the owner's login in one step." />
      <form onSubmit={submit} className="space-y-5 p-5">
        <div className="grid gap-5 sm:grid-cols-2">
          <Field label="Shop name">{(id) => <Input id={id} required maxLength={120} value={f.name} onChange={set("name")} />}</Field>
          <Field label="Category">{(id) => <Input id={id} maxLength={80} value={f.category} onChange={set("category")} placeholder="e.g. Restaurant" />}</Field>
          <Field label="Phone (optional)">{(id) => <Input id={id} maxLength={40} value={f.phone} onChange={set("phone")} />}</Field>
          <Field label="Address (optional)">{(id) => <Input id={id} maxLength={300} value={f.address} onChange={set("address")} />}</Field>
          <Field label="Google review link" hint="From the shop's Google Business Profile → Ask for reviews.">
            {(id) => <Input id={id} type="url" maxLength={500} value={f.google_review_url} onChange={set("google_review_url")} placeholder="https://g.page/r/…/review" />}
          </Field>
          <Field label="Customer page language">{(id) => (
            <Select id={id} value={f.default_language} onChange={(e) => setF({ ...f, default_language: e.target.value as Lang })}>
              <option value="en">English</option><option value="hi">Hindi</option><option value="bn">Bengali</option>
            </Select>
          )}</Field>
          <Field label="Plan" hint={chosen ? planLine(chosen) : "What the shop pays for. You can change it any time."}>
            {(id) => <PlanSelect id={id} value={f.plan} onChange={(plan) => setF({ ...f, plan })} />}
          </Field>
        </div>
        <div className="grid gap-5 rounded-lg bg-ink-50 p-4 sm:grid-cols-2">
          <Field label="Owner's username" hint="Lowercase letters, numbers, . _ -">
            {(id) => <Input id={id} required minLength={3} maxLength={64} pattern="[a-z0-9][a-z0-9._@\-]{2,63}" value={f.client_username}
              onChange={(e) => setF({ ...f, client_username: e.target.value.toLowerCase() })} placeholder="e.g. guptasweets" />}
          </Field>
          <Field label="Owner's password" hint="Generated for you. You can change it.">
            {(id) => <Input id={id} required minLength={8} maxLength={128} value={f.client_password} onChange={set("client_password")} />}
          </Field>
        </div>
        {create.isError && <Alert tone="red">{create.error.message}</Alert>}
        <div className="flex gap-2">
          <Button type="submit" loading={create.isPending}>Create business</Button>
          <Button type="button" variant="ghost" onClick={onDone}>Cancel</Button>
        </div>
      </form>
    </Card>
  );
}

const LINK_BTN = "inline-flex h-8 items-center gap-1.5 rounded-lg bg-white px-3 text-[13px] font-semibold text-ink-800 shadow-card ring-1 ring-inset ring-ink-200 hover:bg-ink-50 hover:ring-ink-300";

function BusinessCard({ b }: { b: AdminBusiness }) {
  const isMainAdmin = !!useMe().data?.is_main_admin;
  const qc = useQueryClient();
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const refresh = () => qc.invalidateQueries({ queryKey: ["admin-businesses"] });
  const pause = useMutation({ mutationFn: () => api.adminUpdateBusiness(b.id, { is_paused: !b.is_paused }), onSuccess: refresh });
  const plans = usePlans();
  const setPlan = useMutation({
    mutationFn: (plan: PlanId) => api.adminUpdateBusiness(b.id, { plan }),
    onSuccess: (out) => {
      refresh();
      qc.invalidateQueries({ queryKey: ["business", b.id] });
      toast("success", `${b.name} is now on ${plans.data?.find((p) => p.id === out.plan)?.label ?? out.plan}.`);
    },
    onError: (e) => toast("error", e.message),
  });
  const changePlan = (plan: PlanId) => {
    if (plan === b.plan) return;
    const label = plans.data?.find((p) => p.id === plan)?.label ?? plan;
    const downgrade = PLAN_RANK[plan] < PLAN_RANK[b.plan];
    const msg = downgrade
      ? `Move ${b.name} down to ${label}? The owner loses the features that plan doesn't include straight away. Their data is kept, and printed QR codes keep working.`
      : `Move ${b.name} up to ${label}?`;
    if (window.confirm(msg)) setPlan.mutate(plan);
  };
  return (
    <Card>
      <div className="flex flex-col gap-4 px-5 py-5 sm:px-6 md:flex-row md:items-center md:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-semibold tracking-[-0.015em]">{b.name}</h2>
            {b.is_paused ? <Badge tone="red">Paused</Badge> : <Badge tone="green">Active</Badge>}
            <Badge tone={b.plan === "starter" ? "gray" : "brand"}>{plans.data?.find((p) => p.id === b.plan)?.label ?? b.plan}</Badge>
            {b.open_complaints > 0 && <Badge tone="amber">{b.open_complaints} open complaint{b.open_complaints === 1 ? "" : "s"}</Badge>}
          </div>
          <dl className="mt-1.5 flex flex-wrap gap-x-5 gap-y-1 text-sm text-ink-500">
            {b.category && <div><dt className="sr-only">Category</dt><dd>{b.category}</dd></div>}
            <div><dt className="sr-only">Reviews</dt><dd className="tabular"><span className="font-medium text-ink-800">{b.review_count}</span> review{b.review_count === 1 ? "" : "s"}</dd></div>
            <div><dt className="sr-only">Created</dt><dd>Since {formatDate(b.created_at)}</dd></div>
            {b.clients.length > 0 && <div><dt className="sr-only">Owner logins</dt><dd>Login: {b.clients.map((c) => c.username).join(", ")}</dd></div>}
          </dl>
        </div>
        <div className="flex flex-wrap gap-2">
          <PlanSelect compact value={b.plan} disabled={setPlan.isPending} onChange={changePlan} />
          <Link to={`/app/b/${b.id}/overview`} className={LINK_BTN}><BarChart3 className="size-3.5" /> Dashboard</Link>
          <Link to={`/app/b/${b.id}/qr`} className={LINK_BTN}><QrCode className="size-3.5" /> QR</Link>
          <Link to={`/app/b/${b.id}/settings`} className={LINK_BTN}><Settings className="size-3.5" /> Settings</Link>
          <Button size="sm" variant={b.is_paused ? "primary" : "secondary"} loading={pause.isPending}
            onClick={() => (b.is_paused || window.confirm(`Pause ${b.name}? The owner won't be able to log in. The QR page keeps working.`)) && pause.mutate()}>
            {b.is_paused ? <><Play className="size-3.5" /> Resume</> : <><Pause className="size-3.5" /> Pause</>}
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setOpen(!open)} aria-expanded={open}>
            {isMainAdmin ? "Logins & AI" : "Logins"} <ChevronDown className={`size-3.5 transition-transform ${open ? "rotate-180" : ""}`} />
          </Button>
        </div>
      </div>
      {open && (
        <div className="grid gap-8 border-t border-ink-100 p-5 sm:p-6 lg:grid-cols-2">
          <Clients b={b} onChange={refresh} />
          {isMainAdmin && <AIKeys businessId={b.id} onChange={refresh} />}
        </div>
      )}
      {b.qr_url && (
        <div className="flex items-center gap-2 rounded-b-2xl border-t border-ink-100 bg-ink-50/60 px-5 py-2.5 text-xs text-ink-500 sm:px-6">
          <span className="shrink-0">Customer page</span> <span className="truncate font-medium text-ink-700">{b.qr_url}</span>
          <button className="shrink-0 rounded-md p-1 text-brand-700 hover:bg-brand-50" aria-label="Copy customer page link"
            onClick={async () => (await copyText(b.qr_url)) && toast("success", "Link copied")}><Copy className="size-3.5" /></button>
        </div>
      )}
    </Card>
  );
}

function Clients({ b, onChange }: { b: AdminBusiness; onChange: () => void }) {
  const toast = useToast();
  const [username, setUsername] = useState("");
  const add = useMutation({
    mutationFn: () => { const password = randomPassword(); return api.adminAddClient(b.id, { username, password }).then(() => password); },
    onSuccess: async (password) => {
      await copyText(`Username: ${username}\nPassword: ${password}`);
      toast("success", `Login created. Password copied: ${password}`);
      setUsername("");
      onChange();
    },
    onError: (e) => toast("error", e.message),
  });
  const reset = useMutation({
    mutationFn: (userId: string) => { const password = randomPassword(); return api.adminResetPassword(b.id, userId, password).then(() => password); },
    onSuccess: async (password) => { await copyText(password); toast("success", `New password copied: ${password}`); },
  });
  const remove = useMutation({ mutationFn: (userId: string) => api.adminRemoveClient(b.id, userId), onSuccess: onChange });
  return (
    <div>
      <h3 className="flex items-center gap-2 text-sm font-semibold"><UserPlus className="size-4" /> Owner logins</h3>
      <ul className="mt-3 divide-y divide-ink-100 rounded-lg ring-1 ring-ink-200">
        {b.clients.length === 0 && <li className="px-3 py-2.5 text-sm text-ink-500">No logins.</li>}
        {b.clients.map((c) => (
          <li key={c.user_id} className="flex items-center justify-between gap-2 px-3 py-2">
            <span className="text-sm font-medium">{c.username}</span>
            <span className="flex gap-1">
              <Button size="sm" variant="ghost" onClick={() => window.confirm(`Reset password for ${c.username}? They'll be signed out.`) && reset.mutate(c.user_id)}>Reset password</Button>
              <Button size="sm" variant="ghost" aria-label={`Remove ${c.username}`} onClick={() => window.confirm(`Remove login ${c.username}?`) && remove.mutate(c.user_id)}><Trash2 className="size-3.5" /></Button>
            </span>
          </li>
        ))}
      </ul>
      <form className="mt-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
        <Input aria-label="New username" required minLength={3} pattern="[a-z0-9][a-z0-9._@\-]{2,63}" placeholder="Add another login (username)"
          value={username} onChange={(e) => setUsername(e.target.value.toLowerCase())} />
        <Button type="submit" size="md" variant="secondary" loading={add.isPending}>Add</Button>
      </form>
    </div>
  );
}

const MODEL_HINT: Record<string, string> = {
  groq: "e.g. llama-3.3-70b-versatile", openai: "e.g. gpt-4o-mini", anthropic: "e.g. claude-haiku-5-5", openai_compatible: "the vendor's model name",
};

function AIKeys({ businessId, onChange }: { businessId: string; onChange: () => void }) {
  const qc = useQueryClient();
  const keys = useQuery({ queryKey: ["ai-keys", businessId], queryFn: () => api.adminAiKeys(businessId) });
  const [f, setF] = useState({ provider: "groq", model: "", api_key: "", base_url: "", label: "" });
  const refresh = () => { qc.invalidateQueries({ queryKey: ["ai-keys", businessId] }); onChange(); };
  const add = useMutation({
    mutationFn: () => api.adminAddAiKey(businessId, f),
    onSuccess: () => { setF({ ...f, api_key: "", label: "" }); refresh(); },
  });
  const remove = useMutation({ mutationFn: (id: string) => api.adminDeleteAiKey(businessId, id), onSuccess: refresh });
  return (
    <div>
      <h3 className="flex items-center gap-2 text-sm font-semibold"><KeyRound className="size-4" /> AI keys for this business</h3>
      <p className="mt-1 text-xs text-ink-500">Tried top to bottom. If one fails or hits its limit, the next is used, then your server default key.</p>
      <ul className="mt-3 divide-y divide-ink-100 rounded-lg ring-1 ring-ink-200">
        {keys.data?.length === 0 && <li className="px-3 py-2.5 text-sm text-ink-500">None. Using the server default key.</li>}
        {keys.data?.map((k, i) => (
          <li key={k.id} className="flex items-start justify-between gap-2 px-3 py-2">
            <div className="min-w-0 text-sm">
              <p className="font-medium">{i + 1}. {k.label} <span className="font-normal text-ink-500">· {k.provider} · {k.model} · ••••{k.key_hint}</span></p>
              {k.last_error ? <p className="text-xs text-red-700">Last error: {k.last_error}</p>
                : <p className="text-xs text-ink-500">{k.last_used_at ? `Last used ${formatDateTime(k.last_used_at)}` : "Not used yet"}</p>}
            </div>
            <Button size="sm" variant="ghost" aria-label={`Delete ${k.label}`} onClick={() => window.confirm(`Delete key ${k.label}?`) && remove.mutate(k.id)}><Trash2 className="size-3.5" /></Button>
          </li>
        ))}
      </ul>
      <form className="mt-3 grid gap-2 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
        <Select aria-label="Provider" value={f.provider} onChange={(e) => setF({ ...f, provider: e.target.value })}>
          <option value="groq">Groq</option><option value="openai">OpenAI</option><option value="anthropic">Anthropic</option>
          <option value="openai_compatible">Other (OpenAI-compatible)</option>
        </Select>
        <Input aria-label="Model" required placeholder={MODEL_HINT[f.provider]} value={f.model} onChange={(e) => setF({ ...f, model: e.target.value })} />
        <Input aria-label="API key" required type="password" autoComplete="off" placeholder="API key" value={f.api_key} onChange={(e) => setF({ ...f, api_key: e.target.value })} />
        <Input aria-label="Label" placeholder="Label (optional)" value={f.label} onChange={(e) => setF({ ...f, label: e.target.value })} />
        {f.provider === "openai_compatible" && (
          <Input aria-label="Base URL" required className="sm:col-span-2" placeholder="https://…/v1" value={f.base_url} onChange={(e) => setF({ ...f, base_url: e.target.value })} />
        )}
        {add.isError && <div className="sm:col-span-2"><Alert tone="red">{add.error.message}</Alert></div>}
        <div><Button type="submit" variant="secondary" loading={add.isPending}><Plus className="size-4" /> Add key</Button></div>
      </form>
    </div>
  );
}

function Partners() {
  const qc = useQueryClient();
  const toast = useToast();
  const list = useQuery({ queryKey: ["admin-partners"], queryFn: api.adminPartners });
  const [username, setUsername] = useState("");
  const refresh = () => qc.invalidateQueries({ queryKey: ["admin-partners"] });
  const add = useMutation({
    mutationFn: () => { const password = randomPassword(); return api.adminAddPartner({ username, password }).then(() => password); },
    onSuccess: async (password) => {
      await copyText(`Login: ${window.location.origin}/login
Username: ${username}
Password: ${password}`);
      toast("success", `Partner login created. Details copied. Password: ${password}`);
      setUsername("");
      refresh();
    },
    onError: (e) => toast("error", e.message),
  });
  const toggle = useMutation({ mutationFn: (p: Partner) => api.adminSwitchPartner(p.id, !p.is_active), onSuccess: refresh,
    onError: (e) => toast("error", e.message) });
  const reset = useMutation({
    mutationFn: (id: string) => { const password = randomPassword(); return api.adminResetPartnerPassword(id, password).then(() => password); },
    onSuccess: async (password) => { await copyText(password); toast("success", `New password copied: ${password}`); },
  });
  const rotate = useMutation({
    mutationFn: api.adminRotatePartnerLogins,
    onSuccess: async (rows) => {
      await copyText(rows.map((r) => `${r.businesses.join(", ") || "(no shop)"}\nUsername: ${r.username}\nPassword: ${r.password}`).join("\n\n"));
      toast("success", `${rows.length} password${rows.length === 1 ? "" : "s"} changed. New logins copied. Send each to its shop owner now; they're not shown again.`);
      refresh();
    },
    onError: (e) => toast("error", e.message),
  });
  return (
    <Card className="mt-10">
      <CardHeader title={<span className="flex items-center gap-2"><ShieldCheck className="size-4" /> Partner admins</span>}
        description={<>Manage every shop, but not AI keys, partners or deleting shops. Off signs them out everywhere at once. Can't sign in to switch someone off? Set <code>PARTNERS_DISABLED=true</code> on Render.</>} />
      <ul className="divide-y divide-ink-100">
        {list.data?.length === 0 && <li className="px-5 py-3 text-sm text-ink-500">No partners yet.</li>}
        {list.data?.map((p) => (
          <li key={p.id} className="flex flex-wrap items-center justify-between gap-2 px-5 py-3">
            <span className="flex items-center gap-2 text-sm font-medium">
              {p.email} {p.blocked_by_setting ? <Badge tone="red">Off (server setting)</Badge>
                : p.is_active ? <Badge tone="green">On</Badge> : <Badge tone="red">Switched off</Badge>}
            </span>
            <span className="flex gap-1">
              <Button size="sm" variant="ghost" onClick={() => window.confirm(`Reset password for ${p.email}? They'll be signed out.`) && reset.mutate(p.id)}>Reset password</Button>
              <Button size="sm" variant={p.is_active ? "secondary" : "primary"} loading={toggle.isPending && toggle.variables?.id === p.id}
                onClick={() => (!p.is_active || window.confirm(`Switch off ${p.email}? They'll be signed out now and can't sign in until you switch them back on. Shops keep working.`)) && toggle.mutate(p)}>
                <Power className="size-3.5" /> {p.is_active ? "Switch off" : "Switch on"}
              </Button>
            </span>
            {p.known_logins.length > 0 && (
              <div className="flex w-full flex-wrap items-center justify-between gap-2 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-900">
                <span>Set the password of {p.known_logins.length} shop login{p.known_logins.length === 1 ? "" : "s"} (they may still know it): {p.known_logins.join(", ")}</span>
                <Button size="sm" variant="secondary" loading={rotate.isPending && rotate.variables === p.id}
                  onClick={() => window.confirm(`Give ${p.known_logins.join(", ")} new passwords? Their owners will be signed out and need the new password from you.`) && rotate.mutate(p.id)}>
                  Change these passwords
                </Button>
              </div>
            )}
          </li>
        ))}
      </ul>
      <form className="flex gap-2 border-t border-ink-100 p-5" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
        <Input aria-label="Partner username" required minLength={3} pattern="[a-z0-9][a-z0-9._@\-]{2,63}" placeholder="Partner's username"
          value={username} onChange={(e) => setUsername(e.target.value.toLowerCase())} />
        <Button type="submit" variant="secondary" className="shrink-0" loading={add.isPending}><UserPlus className="size-4" /> Add partner</Button>
      </form>
    </Card>
  );
}

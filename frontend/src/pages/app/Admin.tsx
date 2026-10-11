import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BarChart3, ChevronDown, Copy, KeyRound, LogOut, Pause, Play, Plus, Power, QrCode, Settings, ShieldCheck, Trash2, UserPlus } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Logo } from "../../components/Logo";
import { Alert, Badge, Button, Card, CardHeader, EmptyState, Field, Input, PageHeader, Select, Skeleton, useToast } from "../../components/ui";
import { api } from "../../lib/api";
import { copyText, formatDate, formatDateTime } from "../../lib/format";
import { useMe } from "../../lib/hooks";
import type { AdminBusiness, AdminBusinessIn, Lang, Partner } from "../../lib/types";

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
      <header className="border-b border-ink-200 bg-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-4 py-3 sm:px-6">
          <span className="flex items-center gap-3"><Logo /> <Badge tone="brand">Admin</Badge></span>
          <Button variant="ghost" size="sm" onClick={() => logout.mutate()}><LogOut className="size-4" /> Sign out</Button>
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-8 sm:px-6">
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
    default_language: "en", client_username: "", client_password: randomPassword() });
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

function BusinessCard({ b }: { b: AdminBusiness }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const refresh = () => qc.invalidateQueries({ queryKey: ["admin-businesses"] });
  const pause = useMutation({ mutationFn: () => api.adminUpdateBusiness(b.id, { is_paused: !b.is_paused }), onSuccess: refresh });
  return (
    <Card>
      <div className="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-base font-semibold">{b.name}</h2>
            {b.is_paused ? <Badge tone="red">Paused</Badge> : <Badge tone="green">Active</Badge>}
            {b.open_complaints > 0 && <Badge tone="amber">{b.open_complaints} open complaint{b.open_complaints === 1 ? "" : "s"}</Badge>}
          </div>
          <p className="mt-0.5 text-sm text-ink-500">
            {[b.category, `${b.review_count} review${b.review_count === 1 ? "" : "s"}`, `since ${formatDate(b.created_at)}`, b.clients.map((c) => c.username).join(", ")].filter(Boolean).join(" · ")}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to={`/app/b/${b.id}/overview`} className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-white px-3 text-sm font-medium shadow-sm ring-1 ring-inset ring-ink-200 hover:bg-ink-50"><BarChart3 className="size-3.5" /> Dashboard</Link>
          <Link to={`/app/b/${b.id}/qr`} className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-white px-3 text-sm font-medium shadow-sm ring-1 ring-inset ring-ink-200 hover:bg-ink-50"><QrCode className="size-3.5" /> QR</Link>
          <Link to={`/app/b/${b.id}/settings`} className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-white px-3 text-sm font-medium shadow-sm ring-1 ring-inset ring-ink-200 hover:bg-ink-50"><Settings className="size-3.5" /> Settings</Link>
          <Button size="sm" variant={b.is_paused ? "primary" : "secondary"} loading={pause.isPending}
            onClick={() => (b.is_paused || window.confirm(`Pause ${b.name}? The owner won't be able to log in. The QR page keeps working.`)) && pause.mutate()}>
            {b.is_paused ? <><Play className="size-3.5" /> Resume</> : <><Pause className="size-3.5" /> Pause</>}
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setOpen(!open)} aria-expanded={open}>
            Logins & AI <ChevronDown className={`size-3.5 transition-transform ${open ? "rotate-180" : ""}`} />
          </Button>
        </div>
      </div>
      {open && (
        <div className="grid gap-6 border-t border-ink-100 p-5 lg:grid-cols-2">
          <Clients b={b} onChange={refresh} />
          <AIKeys businessId={b.id} onChange={refresh} />
        </div>
      )}
      {b.qr_url && (
        <div className="flex items-center gap-2 border-t border-ink-100 px-5 py-2.5 text-xs text-ink-500">
          QR page: <span className="truncate">{b.qr_url}</span>
          <button className="text-brand-700 hover:underline" onClick={async () => (await copyText(b.qr_url)) && toast("success", "Copied")}><Copy className="size-3.5" /></button>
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
  return (
    <Card className="mt-10">
      <CardHeader title={<span className="flex items-center gap-2"><ShieldCheck className="size-4" /> Partner admins</span>}
        description="Full admin access to every shop. Only you can add them or switch them off. Off signs them out everywhere at once." />
      <ul className="divide-y divide-ink-100">
        {list.data?.length === 0 && <li className="px-5 py-3 text-sm text-ink-500">No partners yet.</li>}
        {list.data?.map((p) => (
          <li key={p.id} className="flex flex-wrap items-center justify-between gap-2 px-5 py-3">
            <span className="flex items-center gap-2 text-sm font-medium">
              {p.email} {p.is_active ? <Badge tone="green">On</Badge> : <Badge tone="red">Switched off</Badge>}
            </span>
            <span className="flex gap-1">
              <Button size="sm" variant="ghost" onClick={() => window.confirm(`Reset password for ${p.email}? They'll be signed out.`) && reset.mutate(p.id)}>Reset password</Button>
              <Button size="sm" variant={p.is_active ? "secondary" : "primary"} loading={toggle.isPending && toggle.variables?.id === p.id}
                onClick={() => (!p.is_active || window.confirm(`Switch off ${p.email}? They'll be signed out now and can't sign in until you switch them back on. Shops keep working.`)) && toggle.mutate(p)}>
                <Power className="size-3.5" /> {p.is_active ? "Switch off" : "Switch on"}
              </Button>
            </span>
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

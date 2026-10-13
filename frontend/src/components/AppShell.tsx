import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BarChart3, FileText, Inbox, LayoutDashboard, Lock, LogOut, Menu, MessageSquareText, QrCode, Settings, X } from "lucide-react";
import { Suspense, useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { useBid, useBusiness, useMe } from "../lib/hooks";
import type { Feature } from "../lib/types";
import { Logo } from "./Logo";
import { cx, EmptyState, Spinner } from "./ui";

// Clients (shop owners renting the product) see results only; setup pages are for the admin.
// `feature`: shown with a lock when the shop's plan doesn't include it (the page explains how to upgrade).
const NAV: { to: string; label: string; icon: typeof LayoutDashboard; adminOnly: boolean; feature?: Feature }[] = [
  { to: "overview", label: "Overview", icon: LayoutDashboard, adminOnly: false },
  { to: "reviews", label: "Reviews", icon: MessageSquareText, adminOnly: false },
  { to: "insights", label: "Insights", icon: BarChart3, adminOnly: false, feature: "insights" },
  { to: "complaints", label: "Complaints", icon: Inbox, adminOnly: false },
  { to: "reports", label: "Reports", icon: FileText, adminOnly: false },
  { to: "qr", label: "QR codes", icon: QrCode, adminOnly: true },
  { to: "settings", label: "Settings", icon: Settings, adminOnly: true },
];

function BusinessSwitcher() {
  const bid = useBid();
  const nav = useNavigate();
  const list = useQuery({ queryKey: ["businesses"], queryFn: api.businesses });
  const isAdmin = !!useMe().data?.is_admin;
  return (
    <div>
      <label htmlFor="biz-switch" className="mb-1.5 block px-1 text-xs font-medium text-white/50">Business</label>
      <select id="biz-switch" value={bid} onChange={(e) => (e.target.value === "__admin" ? nav("/admin") : nav(`/app/b/${e.target.value}/overview`))}
        className="block h-10 w-full rounded-[10px] border-0 bg-white/[0.07] px-3 text-sm font-medium text-white ring-1 ring-inset ring-white/15 hover:bg-white/10 focus:ring-2 focus:ring-star [&>option]:text-ink-900">
        {list.data?.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
        {isAdmin && <option value="__admin">← All businesses (admin)</option>}
      </select>
    </div>
  );
}

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const me = useMe();
  const isAdmin = !!me.data?.is_admin;
  const features = useBusiness().data?.features ?? [];
  const qc = useQueryClient();
  const nav = useNavigate();
  const logout = useMutation({
    mutationFn: api.logout,
    onSettled: () => {
      qc.clear();
      nav("/login", { replace: true });
    },
  });
  return (
    <div className="flex h-full flex-col gap-7 px-3 py-5">
      <Link to="/app" className="px-2"><Logo onDark /></Link>
      <BusinessSwitcher />
      <nav className="flex flex-col gap-0.5" aria-label="Main">
        {NAV.filter((n) => isAdmin || !n.adminOnly).map(({ to, label, icon: Icon, feature }) => (
          <NavLink key={to} to={to} onClick={onNavigate}
            className={({ isActive }) => cx("relative flex items-center gap-3 rounded-[10px] px-3 py-2.5 text-sm font-medium transition-colors",
              isActive ? "bg-white/10 text-white before:absolute before:inset-y-2 before:left-0 before:w-[3px] before:rounded-full before:bg-star"
                : "text-white/65 hover:bg-white/[0.06] hover:text-white")}>
            <Icon className="size-[18px]" aria-hidden /> {label}
            {feature && !features.includes(feature) && <Lock className="ml-auto size-3.5 text-white/40" aria-label="Not in your plan" />}
          </NavLink>
        ))}
      </nav>
      <div className="mt-auto border-t border-white/10 pt-4">
        <p className="truncate px-2 text-sm font-medium text-white">{me.data?.name}</p>
        <p className="truncate px-2 text-xs text-white/50">{me.data?.email}</p>
        <button onClick={() => logout.mutate()} className="mt-3 flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-sm text-white/65 hover:bg-white/[0.06] hover:text-white">
          <LogOut className="size-4" aria-hidden /> Sign out
        </button>
      </div>
    </div>
  );
}

export default function AppShell() {
  const business = useBusiness();
  const [mobileOpen, setMobileOpen] = useState(false);

  if (business.isError) {
    return (
      <div className="grid min-h-dvh place-items-center">
        <EmptyState title="Business not found" action={<Link to="/app" className="text-sm font-medium text-brand-700 hover:underline">Go to my businesses</Link>}>
          It may have been deleted, or you don't have access to it.
        </EmptyState>
      </div>
    );
  }

  return (
    <div className="min-h-dvh lg:flex">
      <aside className="hidden w-64 shrink-0 bg-brand-950 lg:block">
        <div className="sticky top-0 h-dvh"><Sidebar /></div>
      </aside>

      <div className="sticky top-0 z-30 flex items-center justify-between bg-brand-950 px-4 py-2.5 text-white lg:hidden">
        <Logo compact onDark />
        <span className="truncate px-3 text-[15px] font-semibold">{business.data?.name}</span>
        <button onClick={() => setMobileOpen(true)} className="-mr-1 rounded-lg p-2 hover:bg-white/10" aria-label="Open menu"><Menu className="size-5" /></button>
      </div>
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Menu">
          <div className="absolute inset-0 bg-brand-950/50" onClick={() => setMobileOpen(false)} />
          <div className="absolute inset-y-0 left-0 w-[19rem] max-w-[85vw] bg-brand-950 shadow-pop">
            <button onClick={() => setMobileOpen(false)} className="absolute right-3 top-4 rounded-lg p-2 text-white/70 hover:bg-white/10 hover:text-white" aria-label="Close menu"><X className="size-5" /></button>
            <Sidebar onNavigate={() => setMobileOpen(false)} />
          </div>
        </div>
      )}

      <main className="min-w-0 flex-1 px-4 py-7 sm:px-6 lg:px-10 lg:py-10">
        <div className="mx-auto max-w-6xl">
          {business.isPending ? <Spinner /> : <Suspense fallback={<Spinner />}><Outlet /></Suspense>}
        </div>
      </main>
    </div>
  );
}

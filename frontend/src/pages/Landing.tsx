import { BarChart3, MessageSquareReply, QrCode, ShieldCheck } from "lucide-react";
import { Link } from "react-router-dom";
import { Logo } from "../components/Logo";
import { useMe } from "../lib/hooks";

const FEATURES = [
  { icon: QrCode, title: "QR code at your counter", body: "Customers scan, tap stars and what they liked, and pick a ready review. They post it on Google themselves." },
  { icon: BarChart3, title: "Know what customers say", body: "Ratings, trends, recurring complaints and compliments, all from your real reviews." },
  { icon: MessageSquareReply, title: "Reply professionally", body: "Draft polite, specific replies in seconds. Edit, then publish to Google when connected." },
  { icon: ShieldCheck, title: "Hear complaints first", body: "Unhappy customers tick what went wrong and it reaches the owner directly, so it can be fixed fast." },
];

export default function Landing() {
  const me = useMe();
  return (
    <div className="min-h-dvh bg-ink-50">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-4 py-5 sm:px-6">
        <Logo />
        <nav className="flex items-center gap-2 text-sm font-medium">
          {me.data ? (
            <Link to="/app" className="rounded-lg bg-brand-700 px-4 py-2 text-white hover:bg-brand-800">Open dashboard</Link>
          ) : (
            <>
              <Link to="/login" className="rounded-lg bg-brand-700 px-4 py-2 text-white hover:bg-brand-800">Sign in</Link>
            </>
          )}
        </nav>
      </header>

      <section className="mx-auto max-w-6xl px-4 pb-16 pt-10 sm:px-6 sm:pt-20">
        <div className="max-w-2xl">
          <p className="mb-4 inline-flex items-center rounded-full bg-brand-50 px-3 py-1 text-xs font-semibold text-brand-800 ring-1 ring-brand-700/15">
            For local shops in India · English, हिन्दी, বাংলা
          </p>
          <h1 className="text-4xl font-semibold tracking-tight text-ink-900 sm:text-5xl sm:leading-[1.1]">
            More genuine Google reviews.<br />Clear answers on what to fix.
          </h1>
          <p className="mt-5 max-w-xl text-lg leading-relaxed text-ink-600">
            ReviewPilot turns your counter QR code into more Google reviews from happy customers, direct complaints you can
            act on, and simple insights for your shop.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link to="/login" className="rounded-lg bg-brand-700 px-5 py-3 text-base font-semibold text-white shadow-sm hover:bg-brand-800">
              Sign in to your dashboard
            </Link>
          </div>
        </div>

        <div className="mt-16 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {FEATURES.map(({ icon: Icon, title, body }) => (
            <div key={title} className="rounded-xl bg-white p-5 shadow-card ring-1 ring-ink-200/70">
              <div className="grid size-9 place-items-center rounded-lg bg-brand-50 text-brand-700"><Icon className="size-5" aria-hidden /></div>
              <h2 className="mt-4 font-semibold">{title}</h2>
              <p className="mt-1.5 text-sm leading-relaxed text-ink-600">{body}</p>
            </div>
          ))}
        </div>
      </section>
      <footer className="border-t border-ink-200 py-6 text-center text-xs text-ink-500">
        ReviewPilot never posts reviews on anyone's behalf. Customers publish their own reviews on Google.
      </footer>
    </div>
  );
}

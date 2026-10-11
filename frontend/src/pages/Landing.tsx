import { Check, Inbox, QrCode, Star } from "lucide-react";
import { Link } from "react-router-dom";
import { Logo } from "../components/Logo";
import { useMe } from "../lib/hooks";

const STEPS = [
  { title: "They scan your counter QR", body: "No app and no login. The page opens in English, Hindi or Bengali." },
  { title: "Happy customers post on Google", body: "They tap what they liked and pick a ready review in their own words. They post it themselves." },
  { title: "Problems reach you directly", body: "Anyone with a complaint can tick what went wrong and it lands in your complaints list. They can still review on Google." },
];

/** A small, static replica of the customer page: the product's real moment, in plain markup (no image to download). */
function CustomerCard() {
  return (
    <div aria-hidden className="mx-auto w-full max-w-[20rem] overflow-hidden rounded-[28px] bg-white shadow-pop ring-1 ring-ink-200/80">
      <div className="bg-brand-700 bg-[linear-gradient(180deg,rgb(255_255_255/0.06),rgb(0_0_0/0.16))] px-5 pb-10 pt-5 text-white">
        <div className="flex items-center gap-3">
          <div className="grid size-11 place-items-center rounded-xl bg-white/15 text-lg font-semibold ring-1 ring-white/25">S</div>
          <div>
            <p className="font-semibold leading-tight">Sharma Sweets</p>
            <p className="text-xs text-white/75">Sweet shop, Park Street</p>
          </div>
        </div>
      </div>
      <div className="-mt-6 px-3 pb-4">
        <div className="rounded-2xl bg-white px-4 pb-4 pt-5 text-center shadow-raise ring-1 ring-ink-200/80">
          <p className="text-[15px] font-semibold">How was your visit?</p>
          <div className="mt-3 flex justify-center gap-1">
            {[1, 2, 3, 4, 5].map((i) => (
              <Star key={i} strokeWidth={1.25} className="size-8 fill-star text-[#d98f0a]" />
            ))}
          </div>
          <p className="mt-2 text-sm font-semibold">Excellent</p>
        </div>
        <div className="mt-3 flex flex-wrap gap-1.5 px-1">
          {["Friendly staff", "Fresh sweets", "Fair prices"].map((c, i) => (
            <span key={c} className={i < 2 ? "inline-flex items-center gap-1 rounded-full bg-brand-700 px-3 py-1.5 text-xs font-medium text-white"
              : "rounded-full px-3 py-1.5 text-xs font-medium text-ink-700 ring-1 ring-inset ring-ink-200"}>
              {i < 2 && <Check className="size-3" />} {c}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}

export default function Landing() {
  const me = useMe();
  return (
    <div className="min-h-dvh bg-ink-50">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-4 py-5 sm:px-6">
        <Logo />
        <Link to={me.data ? "/app" : "/login"}
          className="rounded-[10px] bg-brand-700 px-4 py-2 text-sm font-semibold text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.12)] hover:bg-brand-800">
          {me.data ? "Open dashboard" : "Sign in"}
        </Link>
      </header>

      <section className="mx-auto grid max-w-6xl items-center gap-14 px-4 pb-20 pt-8 sm:px-6 sm:pt-16 lg:grid-cols-[1.1fr_1fr]">
        <div>
          <h1 className="text-[40px] font-semibold leading-[1.05] tracking-[-0.035em] text-ink-900 sm:text-6xl">
            More Google reviews from the customers who loved you.
          </h1>
          <p className="mt-6 max-w-xl text-lg leading-relaxed text-ink-600">
            A QR code on your counter. Customers post on Google in a few taps, and anyone with a problem can tell you
            directly, so you can fix it.
          </p>
          <div className="mt-9 flex flex-wrap items-center gap-x-6 gap-y-3">
            <Link to="/login" className="rounded-xl bg-brand-700 px-6 py-3.5 text-base font-semibold text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.12),0_1px_2px_rgb(8_42_34/0.25)] hover:bg-brand-800">
              Sign in to your dashboard
            </Link>
            <p className="text-sm text-ink-500">English, हिन्दी and বাংলা for your customers</p>
          </div>
        </div>
        <CustomerCard />
      </section>

      <section className="border-t border-ink-200 bg-white">
        <ol className="mx-auto grid max-w-6xl gap-10 px-4 py-16 sm:px-6 md:grid-cols-3 md:gap-8">
          {STEPS.map((s, i) => (
            <li key={s.title}>
              <span className="grid size-9 place-items-center rounded-full bg-brand-50 text-sm font-semibold text-brand-800 ring-1 ring-brand-700/15">
                {i === 0 ? <QrCode className="size-4" aria-hidden /> : i === 1 ? <Star className="size-4 fill-star text-star" aria-hidden /> : <Inbox className="size-4" aria-hidden />}
              </span>
              <h2 className="mt-4 text-lg font-semibold tracking-[-0.015em]">{s.title}</h2>
              <p className="mt-2 max-w-sm leading-relaxed text-ink-600">{s.body}</p>
            </li>
          ))}
        </ol>
      </section>

      <footer className="border-t border-ink-200 px-4 py-8 text-center text-sm text-ink-500">
        ReviewPilot never posts reviews for anyone. Customers publish their own reviews on Google.
      </footer>
    </div>
  );
}

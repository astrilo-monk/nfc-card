import { useMutation, useQuery } from "@tanstack/react-query";
import { Check, ExternalLink, MapPin, Send } from "lucide-react";
import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { Alert, Button, Card, cx, Skeleton, StarPicker, Textarea } from "../components/ui";
import { api } from "../lib/api";
import { copyText } from "../lib/format";
import { ISSUE_KEYS, isHappy, LANG_NAMES, LIKE_KEYS, STRINGS } from "../lib/i18n";
import type { Lang, PublicLink } from "../lib/types";

function readableOn(hex: string): string {
  const n = parseInt(hex.slice(1), 16);
  const [r, g, b] = [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  return 0.299 * r + 0.587 * g + 0.114 * b > 160 ? "#1a1a17" : "#ffffff";
}

export default function ReviewPage() {
  const { slug = "" } = useParams();
  const link = useQuery({ queryKey: ["public-link", slug], queryFn: () => api.publicLink(slug), retry: 1, staleTime: Infinity });

  if (link.isPending) {
    return (
      <Shell>
        <Skeleton className="mx-auto h-14 w-14 rounded-full" />
        <Skeleton className="mx-auto mt-4 h-6 w-2/3" />
        <Skeleton className="mt-8 h-40 w-full rounded-xl" />
      </Shell>
    );
  }
  if (link.isError) {
    return (
      <Shell>
        <Card className="p-8 text-center">
          <h1 className="text-lg font-semibold">This review link isn't active</h1>
          <p className="mt-2 text-sm text-ink-500">Please ask the shop for their current QR code.</p>
        </Card>
      </Shell>
    );
  }
  return <ReviewFlow slug={slug} link={link.data} />;
}

function Shell({ children, accent }: { children: React.ReactNode; accent?: string }) {
  return (
    <div className="min-h-dvh bg-ink-50">
      <div className="h-1.5" style={{ background: accent ?? "var(--color-brand-700)" }} />
      <main className="mx-auto max-w-md px-4 pb-10 pt-6">{children}</main>
    </div>
  );
}

function Chips<K extends string>({ keys, labels, selected, onToggle, label }:
  { keys: readonly K[]; labels: Record<K, string>; selected: K[]; onToggle: (k: K) => void; label: string }) {
  return (
    <div role="group" aria-label={label} className="flex flex-wrap gap-2">
      {keys.map((k) => {
        const on = selected.includes(k);
        return (
          <button key={k} type="button" aria-pressed={on} onClick={() => onToggle(k)}
            className={cx("inline-flex items-center gap-1.5 rounded-full px-3.5 py-2 text-sm font-medium ring-1 ring-inset transition-colors",
              on ? "bg-brand-700 text-white ring-brand-700" : "bg-white text-ink-700 ring-ink-200 active:bg-ink-50")}>
            {on && <Check className="size-3.5" aria-hidden />} {labels[k]}
          </button>
        );
      })}
    </div>
  );
}

const toggle = <K,>(list: K[], k: K) => (list.includes(k) ? list.filter((x) => x !== k) : [...list, k]);

export function ReviewFlow({ slug, link }: { slug: string; link: PublicLink }) {
  const [lang, setLang] = useState<Lang>(link.default_language);
  const t = STRINGS[lang];
  const [rating, setRating] = useState(0);
  const [chips, setChips] = useState<string[]>([]);
  const [note, setNote] = useState("");
  const [review, setReview] = useState("");
  const [writing, setWriting] = useState(false);
  const [sent, setSent] = useState<string | null>(null); // "Customer N" once saved

  useEffect(() => {
    document.title = link.business_name;
  }, [link.business_name]);

  const chooseRating = (r: number) => {
    if (isHappy(r) !== isHappy(rating)) {
      setChips([]);
      suggestions.reset();
      setWriting(false);
      setReview("");
    }
    setRating(r);
  };

  const suggestions = useMutation({
    mutationFn: () => api.suggestions(slug, { rating, liked: chips, text: note, language: lang }),
    onSuccess: (d) => setReview(d.suggestions[0] ?? ""),
  });
  const submit = useMutation({
    mutationFn: (text: string) => api.submitReview(slug, { rating, text, chips }),
    onSuccess: (d) => setSent(d.customer_label),
  });

  const goToGoogle = () => {
    // The <a> opens Google in the same tap; we copy the text and save the review in the background.
    if (review.trim()) void copyText(review.trim());
    if (!submit.isSuccess && !submit.isPending) submit.mutate(review.trim());
    api.googleClick(slug).catch(() => {});
  };

  const initial = link.business_name.trim()[0]?.toUpperCase() ?? "?";
  const happy = isHappy(rating);

  return (
    <Shell accent={link.brand_color}>
      <div className="mb-4 flex justify-end">
        <label className="sr-only" htmlFor="lang">Language</label>
        <select id="lang" value={lang} onChange={(e) => setLang(e.target.value as Lang)}
          className="rounded-md border-0 bg-transparent py-1 pl-2 pr-7 text-sm text-ink-600 ring-1 ring-ink-200 focus:ring-2 focus:ring-brand-600">
          {(Object.keys(LANG_NAMES) as Lang[]).map((l) => <option key={l} value={l}>{LANG_NAMES[l]}</option>)}
        </select>
      </div>

      <header className="text-center">
        {link.logo_url ? (
          <img src={link.logo_url} alt="" width={64} height={64} className="mx-auto size-16 rounded-2xl object-cover ring-1 ring-ink-200" />
        ) : (
          <div className="mx-auto grid size-16 place-items-center rounded-2xl text-2xl font-semibold"
            style={{ background: link.brand_color, color: readableOn(link.brand_color) }} aria-hidden>{initial}</div>
        )}
        <p className="mt-3 text-lg font-semibold">{link.business_name}</p>
        {(link.category || link.address) && (
          <p className="mt-0.5 flex items-center justify-center gap-1 text-sm text-ink-500">
            {link.address && <MapPin className="size-3.5 shrink-0" aria-hidden />}
            <span>{[link.category, link.address].filter(Boolean).join(" · ")}</span>
          </p>
        )}
        {link.welcome_message && <p className="mt-3 text-sm text-ink-600">{link.welcome_message}</p>}
      </header>

      <Card className="mt-6 px-4 py-6 text-center">
        <h1 className="text-[17px] font-semibold leading-snug">{t.rateTitle(link.business_name)}</h1>
        <div className="mt-5">
          <StarPicker value={rating} onChange={sent ? () => {} : chooseRating} labels={t.ratingLabels} legend={t.tapStar} />
        </div>
        <p className="mt-3 h-5 text-sm font-medium text-ink-600" aria-live="polite">
          {rating ? t.ratingLabels[rating - 1] : t.tapStar}
        </p>
      </Card>

      {/* 4-5 stars: pick what you liked -> 3 options -> copy -> Google */}
      {rating > 0 && happy && (
        <Card className="mt-4 space-y-4 p-4">
          <div>
            <p className="mb-2.5 text-sm font-medium">{t.likedTitle}</p>
            <Chips keys={LIKE_KEYS} labels={t.likes} selected={chips as typeof LIKE_KEYS[number][]} label={t.likedTitle}
              onToggle={(k) => setChips(toggle(chips, k))} />
          </div>
          <div>
            <label htmlFor="extra" className="text-sm font-medium">{t.extraLabel}</label>
            <Textarea id="extra" rows={2} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} className="mt-1.5 text-base" />
          </div>
          {!suggestions.data && !writing && (
            <div className="grid gap-2">
              <Button size="lg" onClick={() => suggestions.mutate()} loading={suggestions.isPending}>
                {suggestions.isPending ? t.loadingOptions : t.showOptions}
              </Button>
              <Button variant="ghost" onClick={() => { setWriting(true); setReview(note); }}>{t.writeOwn}</Button>
            </div>
          )}
          {suggestions.isError && <Alert tone="red">{suggestions.error.message}</Alert>}

          {suggestions.data && (
            <div role="radiogroup" aria-label={t.pickOne} className="space-y-2">
              <p className="text-sm font-medium">{t.pickOne}</p>
              {suggestions.data.suggestions.map((s) => (
                <button key={s} type="button" role="radio" aria-checked={review === s} onClick={() => setReview(s)}
                  className={cx("block w-full rounded-lg px-3.5 py-3 text-left text-[15px] leading-relaxed ring-1 ring-inset",
                    review === s ? "bg-brand-50 ring-2 ring-brand-600" : "bg-white ring-ink-200")}>
                  {s}
                </button>
              ))}
            </div>
          )}
          {(suggestions.data || writing) && (
            <div>
              <label htmlFor="review" className="text-sm font-medium">{t.yourReview}</label>
              <Textarea id="review" rows={4} maxLength={2000} value={review} onChange={(e) => setReview(e.target.value)} className="mt-1.5 text-base" />
            </div>
          )}

          {(suggestions.data || writing) && (link.google_review_url ? (
            <div>
              <a href={link.google_review_url} target="_blank" rel="noopener noreferrer" onClick={goToGoogle}
                className="flex h-12 w-full items-center justify-center gap-2 rounded-lg bg-brand-700 text-base font-semibold text-white shadow-sm hover:bg-brand-800">
                <ExternalLink className="size-4" aria-hidden /> {t.postOnGoogle}
              </a>
              <p className="mt-2 text-xs leading-relaxed text-ink-500">{submit.isSuccess ? t.thanksGoogle : t.postHint}</p>
            </div>
          ) : sent ? (
            <p className="text-sm text-brand-900" role="status">{t.noGoogleLink}</p>
          ) : (
            <Button size="lg" className="w-full" onClick={() => submit.mutate(review.trim())} loading={submit.isPending}>
              <Send className="size-4" /> {t.sendToOwner}
            </Button>
          ))}
        </Card>
      )}

      {/* 1-3 stars: tick what went wrong -> straight to the owner */}
      {rating > 0 && !happy && (
        <Card className="mt-4 space-y-4 p-4">
          {sent ? (
            <p className="text-[15px] font-medium text-brand-900" role="status">{t.sentTitle(sent)}</p>
          ) : (
            <>
              <div>
                <p className="mb-2.5 text-sm font-medium">{t.issuesTitle}</p>
                <Chips keys={ISSUE_KEYS} labels={t.issues} selected={chips as typeof ISSUE_KEYS[number][]} label={t.issuesTitle}
                  onToggle={(k) => setChips(toggle(chips, k))} />
              </div>
              <div>
                <label htmlFor="note" className="text-sm font-medium">{t.extraLabel}</label>
                <Textarea id="note" rows={2} maxLength={2000} value={note} onChange={(e) => setNote(e.target.value)} className="mt-1.5 text-base" />
              </div>
              {submit.isError && <Alert tone="red">{submit.error.message}</Alert>}
              <Button size="lg" className="w-full" onClick={() => submit.mutate(note.trim())} loading={submit.isPending}
                disabled={!chips.length && !note.trim()}>
                <Send className="size-4" /> {t.sendToOwner}
              </Button>
            </>
          )}
          {link.google_review_url && (
            <a href={link.google_review_url} target="_blank" rel="noopener noreferrer" onClick={() => api.googleClick(slug).catch(() => {})}
              className="block text-center text-xs text-ink-400 underline underline-offset-2">
              {t.alsoGoogle}
            </a>
          )}
        </Card>
      )}

      <p className="mt-8 text-center text-xs text-ink-400">ReviewPilot · Reviews are written and posted by customers.</p>
    </Shell>
  );
}

import { useMutation, useQuery } from "@tanstack/react-query";
import { Check, ExternalLink, MapPin, Send, Sparkles } from "lucide-react";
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
  return 0.299 * r + 0.587 * g + 0.114 * b > 160 ? "#151a18" : "#ffffff";
}

export default function ReviewPage() {
  const { slug = "" } = useParams();
  const link = useQuery({ queryKey: ["public-link", slug], queryFn: () => api.publicLink(slug), retry: 1, staleTime: Infinity });

  if (link.isPending) {
    return (
      <Shell>
        <Card className="px-5 py-7"><Skeleton className="mx-auto h-5 w-3/4" /><Skeleton className="mx-auto mt-6 h-12 w-64" /></Card>
      </Shell>
    );
  }
  if (link.isError) {
    return (
      <Shell>
        <Card className="p-8 text-center">
          <h1 className="text-lg font-semibold">This review link isn't active</h1>
          <p className="mt-2 text-sm text-ink-500">Ask the shop for their current QR code.</p>
        </Card>
      </Shell>
    );
  }
  return <ReviewFlow slug={slug} link={link.data} />;
}

/** The shop's own colour as a signboard across the top; the content card sits over its lower edge. */
function Shell({ children, sign, color = "#0f5f4c" }: { children: React.ReactNode; sign?: React.ReactNode; color?: string }) {
  return (
    <div className="min-h-dvh bg-ink-50">
      <div style={{ backgroundColor: color, color: readableOn(color),
        backgroundImage: "linear-gradient(180deg, rgb(255 255 255 / 0.06), rgb(0 0 0 / 0.16))" }}>
        <div className="mx-auto max-w-md px-4 pb-16 pt-4">{sign ?? <div className="h-24" />}</div>
      </div>
      <main className="mx-auto -mt-10 max-w-md px-4 pb-10">{children}</main>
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
            className={cx("inline-flex min-h-10 items-center gap-1.5 rounded-full px-4 text-[15px] font-medium ring-1 ring-inset transition-colors",
              on ? "bg-brand-700 text-white ring-brand-700" : "bg-white text-ink-700 ring-ink-200 active:bg-ink-50")}>
            {on && <Check className="size-4" aria-hidden />} {labels[k]}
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
    // Writing their own: their draft (plus ticked chips) is what the AI works from.
    mutationFn: () => api.suggestions(slug, { rating, liked: chips, text: writing ? review.trim().slice(0, 500) : "", language: lang }),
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
  const onDark = readableOn(link.brand_color) === "#ffffff";

  const sign = (
    <>
      <div role="radiogroup" aria-label="Language" className="flex justify-end gap-1">
        {(Object.keys(LANG_NAMES) as Lang[]).map((l) => (
          <button key={l} type="button" role="radio" aria-checked={lang === l} onClick={() => setLang(l)}
            className={cx("rounded-full px-3 py-1 text-[13px] font-medium transition-colors",
              lang === l ? (onDark ? "bg-white text-ink-900" : "bg-ink-900 text-white")
                : (onDark ? "text-white/80 hover:bg-white/10" : "text-ink-800/80 hover:bg-black/5"))}>
            {LANG_NAMES[l]}
          </button>
        ))}
      </div>
      <header className="mt-6 flex items-center gap-4">
        {link.logo_url ? (
          <img src={link.logo_url} alt="" width={64} height={64} className="size-16 shrink-0 rounded-2xl bg-white object-cover shadow-raise" />
        ) : (
          <div aria-hidden className={cx("grid size-16 shrink-0 place-items-center rounded-2xl text-2xl font-semibold ring-1",
            onDark ? "bg-white/15 ring-white/25" : "bg-black/5 ring-black/10")}>{initial}</div>
        )}
        <div className="min-w-0">
          <p className="text-xl font-semibold leading-tight tracking-[-0.02em]">{link.business_name}</p>
          {(link.category || link.address) && (
            <p className={cx("mt-1 flex items-start gap-1 text-sm", onDark ? "text-white/80" : "text-ink-700")}>
              {link.address && <MapPin className="mt-0.5 size-3.5 shrink-0" aria-hidden />}
              <span>{[link.category, link.address].filter(Boolean).join(", ")}</span>
            </p>
          )}
        </div>
      </header>
    </>
  );

  return (
    <Shell sign={sign} color={link.brand_color}>
      <Card className="px-4 pb-6 pt-7 text-center shadow-raise">
        {link.welcome_message && <p className="mx-auto mb-4 max-w-xs text-sm leading-relaxed text-ink-600">{link.welcome_message}</p>}
        <h1 className="mx-auto max-w-xs text-xl font-semibold leading-snug tracking-[-0.02em]">{t.rateTitle(link.business_name)}</h1>
        <div className="mt-6">
          <StarPicker value={rating} onChange={sent ? () => {} : chooseRating} labels={t.ratingLabels} legend={t.tapStar} />
        </div>
        <p className={cx("mt-4 h-5 text-[15px] font-semibold", rating ? "text-ink-900" : "text-ink-500")} aria-live="polite">
          {rating ? t.ratingLabels[rating - 1] : t.tapStar}
        </p>
      </Card>

      {/* 4-5 stars: pick what you liked -> 3 options -> copy -> Google */}
      {rating > 0 && happy && (
        <Card className="mt-4 space-y-5 p-5">
          <div>
            <p className="mb-3 text-[15px] font-semibold">{t.likedTitle}</p>
            <Chips keys={LIKE_KEYS} labels={t.likes} selected={chips as typeof LIKE_KEYS[number][]} label={t.likedTitle}
              onToggle={(k) => setChips(toggle(chips, k))} />
          </div>
          {!suggestions.data && !writing && (
            <div className="grid gap-1">
              <Button size="lg" onClick={() => suggestions.mutate()} loading={suggestions.isPending}>
                {suggestions.isPending ? t.loadingOptions : t.showOptions}
              </Button>
              <Button variant="ghost" onClick={() => setWriting(true)}>{t.writeOwn}</Button>
            </div>
          )}
          {suggestions.isError && <Alert tone="red">{suggestions.error.message}</Alert>}

          {suggestions.data && (
            <div role="radiogroup" aria-label={t.pickOne} className="space-y-2">
              <p className="text-[15px] font-semibold">{t.pickOne}</p>
              {suggestions.data.suggestions.map((s) => {
                const on = review === s;
                return (
                  <button key={s} type="button" role="radio" aria-checked={on} onClick={() => setReview(s)}
                    className={cx("flex w-full gap-3 rounded-xl px-4 py-3.5 text-left text-[15px] leading-relaxed ring-inset transition-colors",
                      on ? "bg-brand-50 ring-2 ring-brand-600" : "bg-white ring-1 ring-ink-200 active:bg-ink-50")}>
                    <span aria-hidden className={cx("mt-1 grid size-4 shrink-0 place-items-center rounded-full ring-1",
                      on ? "bg-brand-700 ring-brand-700" : "ring-ink-300")}>{on && <Check className="size-3 text-white" strokeWidth={3} />}</span>
                    <span>{s}</span>
                  </button>
                );
              })}
            </div>
          )}
          {(suggestions.data || writing) && (
            <div>
              <label htmlFor="review" className="text-sm font-medium text-ink-700">{t.yourReview}</label>
              <Textarea id="review" rows={4} maxLength={2000} value={review} onChange={(e) => setReview(e.target.value)} className="mt-1.5" />
              {writing && !suggestions.data && (
                <Button variant="secondary" className="mt-2 w-full" onClick={() => suggestions.mutate()} loading={suggestions.isPending}>
                  {!suggestions.isPending && <Sparkles className="size-4 text-marigold-700" aria-hidden />}
                  {suggestions.isPending ? t.loadingOptions : t.aiHelp}
                </Button>
              )}
            </div>
          )}

          {(suggestions.data || writing) && (link.google_review_url ? (
            // Sticks to the bottom of the screen so the next step is always one thumb away.
            <div className="sticky bottom-0 -mx-5 -mb-5 rounded-b-2xl border-t border-ink-100 bg-white/95 px-5 pb-5 pt-3 backdrop-blur">
              <a href={link.google_review_url} target="_blank" rel="noopener noreferrer" onClick={goToGoogle}
                className="flex h-12 w-full items-center justify-center gap-2 rounded-xl bg-brand-700 text-base font-semibold text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.12),0_1px_2px_rgb(8_42_34/0.25)] hover:bg-brand-800 active:translate-y-px">
                <ExternalLink className="size-4" aria-hidden /> {t.postOnGoogle}
              </a>
              <p className="mt-2 text-xs leading-relaxed text-ink-500">{submit.isSuccess ? t.thanksGoogle : t.postHint}</p>
            </div>
          ) : sent ? (
            <p className="rounded-xl bg-brand-50 px-4 py-3 text-sm text-brand-900" role="status">{t.noGoogleLink}</p>
          ) : (
            <Button size="lg" className="w-full" onClick={() => submit.mutate(review.trim())} loading={submit.isPending}>
              <Send className="size-4" /> {t.sendToOwner}
            </Button>
          ))}
        </Card>
      )}

      {/* 1-3 stars: tick what went wrong -> straight to the owner */}
      {rating > 0 && !happy && (
        <Card className="mt-4 space-y-5 p-5">
          {sent ? (
            <div className="flex gap-3" role="status">
              <span className="grid size-8 shrink-0 place-items-center rounded-full bg-brand-700 text-white"><Check className="size-4" strokeWidth={3} aria-hidden /></span>
              <p className="text-[15px] font-medium leading-relaxed text-ink-900">{t.sentTitle(sent)}</p>
            </div>
          ) : (
            <>
              <div>
                <p className="mb-3 text-[15px] font-semibold">{t.issuesTitle}</p>
                <Chips keys={ISSUE_KEYS} labels={t.issues} selected={chips as typeof ISSUE_KEYS[number][]} label={t.issuesTitle}
                  onToggle={(k) => setChips(toggle(chips, k))} />
              </div>
              <div>
                <label htmlFor="note" className="text-sm font-medium text-ink-700">{t.extraLabel}</label>
                <Textarea id="note" rows={2} maxLength={2000} value={note} onChange={(e) => setNote(e.target.value)} className="mt-1.5" />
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
              className="block text-center text-xs text-ink-500 underline underline-offset-2">
              {t.alsoGoogle}
            </a>
          )}
        </Card>
      )}

      <p className="mt-8 text-center text-xs text-ink-400">Reviews are written and posted by customers.</p>
    </Shell>
  );
}

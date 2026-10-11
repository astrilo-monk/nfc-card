import { Loader2, Star, X } from "lucide-react";
import {
  createContext, useCallback, useContext, useEffect, useId, useRef, useState,
  type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from "react";

export const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

// --- Button ---------------------------------------------------------------------------------------

const BTN = {
  primary: "bg-brand-700 text-white hover:bg-brand-800 shadow-[inset_0_1px_0_rgb(255_255_255/0.12),0_1px_2px_rgb(8_42_34/0.25)] disabled:bg-brand-700/45 disabled:shadow-none",
  secondary: "bg-white text-ink-800 ring-1 ring-inset ring-ink-200 hover:bg-ink-50 hover:ring-ink-300 shadow-card disabled:text-ink-400",
  ghost: "text-ink-600 hover:bg-ink-100 hover:text-ink-900 disabled:text-ink-300",
  danger: "bg-white text-red-700 ring-1 ring-inset ring-red-200 hover:bg-red-50",
};
const SIZE = { sm: "h-8 px-3 text-[13px] gap-1.5 rounded-lg", md: "h-10 px-4 text-sm gap-2 rounded-[10px]", lg: "h-12 px-5 text-base gap-2 rounded-xl" };
const BTN_BASE = "inline-flex shrink-0 items-center justify-center whitespace-nowrap font-semibold transition-[background-color,box-shadow,transform] active:translate-y-px disabled:cursor-not-allowed disabled:active:translate-y-0";

export function Button({ variant = "primary", size = "md", loading, className, children, disabled, ...p }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: keyof typeof BTN; size?: keyof typeof SIZE; loading?: boolean }) {
  return (
    <button {...p} disabled={disabled || loading} className={cx(BTN_BASE, BTN[variant], SIZE[size], className)}>
      {loading && <Loader2 className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

export function ButtonLink({ variant = "secondary", size = "md", className, ...p }:
  React.AnchorHTMLAttributes<HTMLAnchorElement> & { variant?: keyof typeof BTN; size?: keyof typeof SIZE }) {
  return <a {...p} className={cx(BTN_BASE, BTN[variant], SIZE[size], className)} />;
}

// --- Layout primitives ------------------------------------------------------------------------------

export function Card({ className, children, ...p }: React.HTMLAttributes<HTMLDivElement>) {
  return <div {...p} className={cx("rounded-2xl bg-white shadow-card ring-1 ring-ink-200/80", className)}>{children}</div>;
}

export function CardHeader({ title, description, action }: { title: ReactNode; description?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-4 border-b border-ink-100 px-5 py-4 sm:px-6">
      <div className="min-w-0">
        <h2 className="text-base font-semibold text-ink-900">{title}</h2>
        {description && <div className="mt-1 text-sm leading-relaxed text-ink-500">{description}</div>}
      </div>
      {action}
    </div>
  );
}

export function PageHeader({ title, description, actions }: { title: string; description?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-7 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        <h1 className="text-[26px] font-semibold leading-tight tracking-[-0.025em] text-ink-900 sm:text-3xl">{title}</h1>
        {description && <div className="mt-1.5 max-w-2xl text-[15px] leading-relaxed text-ink-500">{description}</div>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

const BADGE = {
  gray: "bg-ink-100 text-ink-700 ring-ink-500/10",
  green: "bg-emerald-50 text-emerald-800 ring-emerald-600/15",
  red: "bg-red-50 text-red-800 ring-red-600/15",
  amber: "bg-marigold-50 text-marigold-700 ring-marigold-700/15",
  blue: "bg-sky-50 text-sky-800 ring-sky-600/15",
  brand: "bg-brand-50 text-brand-800 ring-brand-700/15",
  violet: "bg-violet-50 text-violet-800 ring-violet-600/15",
};

export function Badge({ tone = "gray", children, className }: { tone?: keyof typeof BADGE; children: ReactNode; className?: string }) {
  return <span className={cx("inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset", BADGE[tone], className)}>{children}</span>;
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cx("animate-pulse rounded-md bg-ink-100", className)} aria-hidden />;
}

export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <div role="status" className="flex items-center justify-center gap-2 py-10 text-sm text-ink-500">
      <Loader2 className="size-4 animate-spin" aria-hidden /> {label}…
    </div>
  );
}

export function EmptyState({ icon, title, children, action }: { icon?: ReactNode; title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center px-6 py-12 text-center">
      {icon && <div className="mb-4 grid size-12 place-items-center rounded-2xl bg-brand-50 text-brand-700 ring-1 ring-brand-700/10">{icon}</div>}
      <h3 className="text-base font-semibold text-ink-900">{title}</h3>
      {children && <div className="mt-1.5 max-w-md text-sm leading-relaxed text-ink-500">{children}</div>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export function Alert({ tone = "amber", title, children, action }: { tone?: "amber" | "red" | "blue" | "green"; title?: ReactNode; children?: ReactNode; action?: ReactNode }) {
  const t = { amber: "bg-marigold-50 ring-marigold-100 text-marigold-700", red: "bg-red-50 ring-red-200 text-red-900",
    blue: "bg-sky-50 ring-sky-200 text-sky-900", green: "bg-emerald-50 ring-emerald-200 text-emerald-900" }[tone];
  return (
    <div role={tone === "red" ? "alert" : "status"} className={cx("flex flex-col gap-2 rounded-xl px-4 py-3 text-sm leading-relaxed ring-1 sm:flex-row sm:items-center sm:justify-between", t)}>
      <div>
        {title && <p className="font-semibold">{title}</p>}
        {children && <div className={cx(!!title && "mt-0.5", "opacity-90")}>{children}</div>}
      </div>
      {action}
    </div>
  );
}

// --- Forms -------------------------------------------------------------------------------------------

// 16px text on phones: iOS Safari zooms the whole page into any smaller field when it's focused.
const FIELD = "block rounded-[10px] border-0 bg-white px-3 text-base text-ink-900 shadow-card ring-1 ring-inset ring-ink-200 transition-shadow placeholder:text-ink-400 hover:ring-ink-300 focus:outline-none focus:ring-2 focus:ring-inset focus:ring-brand-600 disabled:bg-ink-50 disabled:text-ink-500 sm:text-sm";

export function Field({ label, hint, error, children, id }: { label: ReactNode; hint?: ReactNode; error?: string; children: (id: string) => ReactNode; id?: string }) {
  const auto = useId();
  const fid = id ?? auto;
  return (
    <div>
      <label htmlFor={fid} className="mb-1.5 block text-sm font-medium text-ink-700">{label}</label>
      {children(fid)}
      {hint && !error && <div className="mt-1.5 text-xs leading-relaxed text-ink-500">{hint}</div>}
      {error && <p className="mt-1.5 text-xs text-red-700">{error}</p>}
    </div>
  );
}

// Full width unless the caller sets an unprefixed width (responsive ones like sm:w-36 still override at their breakpoint).
const width = (c?: string) => (/(^|\s)w-/.test(c ?? "") ? "" : "w-full");
export const Input = (p: InputHTMLAttributes<HTMLInputElement>) => <input {...p} className={cx(FIELD, width(p.className), "h-11 sm:h-10", p.className)} />;
export const Textarea = (p: TextareaHTMLAttributes<HTMLTextAreaElement>) => <textarea {...p} className={cx(FIELD, "w-full py-2.5 leading-relaxed", p.className)} />;
export const Select = (p: SelectHTMLAttributes<HTMLSelectElement>) => <select {...p} className={cx(FIELD, width(p.className), "h-11 pr-8 sm:h-10", p.className)} />;

// --- Stars ---------------------------------------------------------------------------------------------

export function Stars({ rating, size = "sm" }: { rating: number; size?: "sm" | "md" }) {
  const s = size === "sm" ? "size-3.5" : "size-5";
  return (
    <span className="inline-flex items-center gap-0.5" role="img" aria-label={`${rating} out of 5 stars`}>
      {[1, 2, 3, 4, 5].map((i) => (
        <Star key={i} className={cx(s, i <= rating ? "fill-star text-star" : "fill-ink-200 text-ink-200")} strokeWidth={1.5} aria-hidden />
      ))}
    </span>
  );
}

/** Accessible star picker: a radio group operable by touch, mouse and keyboard. */
export function StarPicker({ value, onChange, labels, legend }: { value: number; onChange: (v: number) => void; labels: string[]; legend: string }) {
  const name = useId();
  return (
    <fieldset>
      <legend className="sr-only">{legend}</legend>
      <div className="flex justify-center gap-1 sm:gap-2">
        {[1, 2, 3, 4, 5].map((i) => (
          <label key={i} className="cursor-pointer rounded-2xl p-1 has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-brand-600">
            <input type="radio" name={name} value={i} checked={value === i} onChange={() => onChange(i)} className="sr-only" aria-label={`${i} – ${labels[i - 1]}`} />
            <Star strokeWidth={1.25} aria-hidden
              className={cx("size-12 transition-[transform,color,fill] duration-150 active:scale-90 sm:size-14",
                i <= value ? "scale-105 fill-star text-[#d98f0a] drop-shadow-[0_2px_6px_rgb(242_165_22/0.35)]" : "fill-white text-ink-300")} />
          </label>
        ))}
      </div>
    </fieldset>
  );
}

// --- Tabs / segmented ------------------------------------------------------------------------------------

export function Segmented<T extends string>({ value, onChange, options, label }: { value: T; onChange: (v: T) => void; options: { value: T; label: string }[]; label: string }) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex flex-wrap gap-1 rounded-xl bg-ink-100 p-1 ring-1 ring-inset ring-ink-200/60">
      {options.map((o) => (
        <button key={o.value} type="button" role="radio" aria-checked={value === o.value} onClick={() => onChange(o.value)}
          className={cx("rounded-lg px-3 py-1.5 text-sm font-medium transition-colors",
            value === o.value ? "bg-white text-ink-900 shadow-card ring-1 ring-ink-200/70" : "text-ink-600 hover:text-ink-900")}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

// --- Drawer --------------------------------------------------------------------------------------------------

export function Drawer({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: string; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const prev = document.activeElement as HTMLElement | null;
    ref.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
      prev?.focus();
    };
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-40">
      <div className="absolute inset-0 bg-brand-950/40" onClick={onClose} aria-hidden />
      <div ref={ref} tabIndex={-1} role="dialog" aria-modal="true" aria-label={title}
        className="absolute inset-y-0 right-0 flex w-full max-w-xl flex-col bg-white shadow-pop outline-none">
        <div className="flex items-center justify-between border-b border-ink-100 px-5 py-3.5">
          <h2 className="font-semibold">{title}</h2>
          <Button variant="ghost" size="sm" onClick={onClose} aria-label="Close"><X className="size-4" /></Button>
        </div>
        <div className="flex-1 overflow-y-auto">{children}</div>
      </div>
    </div>
  );
}

// --- Toasts ------------------------------------------------------------------------------------------------------

type Toast = { id: number; tone: "success" | "error"; text: string };
const ToastCtx = createContext<(tone: Toast["tone"], text: string) => void>(() => {});

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const push = useCallback((tone: Toast["tone"], text: string) => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t, { id, tone, text }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 4500);
  }, []);
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div aria-live="polite" className="pointer-events-none fixed inset-x-0 bottom-4 z-50 flex flex-col items-center gap-2 px-4">
        {toasts.map((t) => (
          <div key={t.id} role={t.tone === "error" ? "alert" : "status"}
            className={cx("pointer-events-auto max-w-md rounded-xl px-4 py-3 text-sm font-medium leading-snug shadow-pop",
              t.tone === "error" ? "bg-red-700 text-white" : "bg-brand-950 text-white")}>
            {t.text}
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}

export const useToast = () => useContext(ToastCtx);

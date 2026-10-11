import { Star } from "lucide-react";
import { cx } from "./ui";

export function Logo({ compact, onDark }: { compact?: boolean; onDark?: boolean }) {
  return (
    <span className="inline-flex items-center gap-2.5">
      <span className={cx("grid size-8 place-items-center rounded-[10px]",
        onDark ? "bg-white/10 ring-1 ring-white/15" : "bg-brand-700 shadow-[inset_0_1px_0_rgb(255_255_255/0.15)]")}>
        <Star className="size-4 fill-star text-star" aria-hidden />
      </span>
      {!compact && <span className={cx("text-[17px] font-semibold tracking-[-0.02em]", onDark ? "text-white" : "text-ink-900")}>ReviewPilot</span>}
    </span>
  );
}

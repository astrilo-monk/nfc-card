import { Star } from "lucide-react";

export function Logo({ compact }: { compact?: boolean }) {
  return (
    <span className="inline-flex items-center gap-2">
      <span className="grid size-8 place-items-center rounded-lg bg-brand-700 shadow-sm">
        <Star className="size-4 fill-star text-star" aria-hidden />
      </span>
      {!compact && <span className="text-[17px] font-semibold tracking-tight text-ink-900">ReviewPilot</span>}
    </span>
  );
}

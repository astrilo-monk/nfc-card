import { Lock } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { useFeature, useMe } from "../lib/hooks";
import type { Feature } from "../lib/types";
import { Card, cx, EmptyState } from "./ui";

// Display names and the lowest plan that includes each feature. The server's app/plans.py is the source of truth;
// this only decides what to show, it never grants anything.
export const FEATURE_INFO: Record<Feature, { name: string; plan: string; pitch: string }> = {
  google_reviews: { name: "Google review sync", plan: "Growth", pitch: "See every Google review next to the ones from your QR code." },
  insights: { name: "Insights", plan: "Growth", pitch: "What customers praise and complain about most, with the reviews behind each point." },
  pdf_reports: { name: "PDF reports", plan: "Growth", pitch: "A printable summary of any period: ratings, trends, topics and suggested actions." },
  scan_funnel: { name: "Scan tracking", plan: "Growth", pitch: "How many scans turn into review options and Google visits." },
  review_replies: { name: "Review replies", plan: "Pro", pitch: "Replies to your Google reviews, drafted and posted for you." },
};

function UpgradeNote({ feature }: { feature: Feature }) {
  const isAdmin = !!useMe().data?.is_admin;
  const info = FEATURE_INFO[feature];
  return isAdmin
    ? <>Not in this shop's plan. <Link to="/admin" className="font-medium text-brand-700 hover:underline">Change the plan on the Admin page</Link> to switch it on.</>
    : <>{info.name} comes with the {info.plan} plan. Contact your provider to upgrade.</>;
}

/** Full-page lock: shown instead of a page the plan doesn't include. */
export function PlanGate({ feature, children }: { feature: Feature; children: ReactNode }) {
  if (useFeature(feature)) return <>{children}</>;
  return <LockedCard feature={feature} />;
}

/** A card-sized lock for one section of a page. */
export function LockedCard({ feature, className }: { feature: Feature; className?: string }) {
  const info = FEATURE_INFO[feature];
  return (
    <Card className={className}>
      <EmptyState icon={<Lock className="size-5" />} title={`${info.name} · ${info.plan} plan`}>
        <p>{info.pitch}</p>
        <p className="mt-2"><UpgradeNote feature={feature} /></p>
      </EmptyState>
    </Card>
  );
}

/** One-line lock for a button or small block. */
export function LockedLine({ feature, className }: { feature: Feature; className?: string }) {
  return (
    <p className={cx("flex items-start gap-2 text-sm text-ink-500", className)}>
      <Lock className="mt-0.5 size-4 shrink-0" aria-hidden /> <span><UpgradeNote feature={feature} /></span>
    </p>
  );
}

export function LimitNote({ what, limit, className }: { what: string; limit: number; className?: string }) {
  const isAdmin = !!useMe().data?.is_admin;
  return (
    <p className={cx("flex items-start gap-2 text-sm text-ink-500", className)}>
      <Lock className="mt-0.5 size-4 shrink-0" aria-hidden />
      <span>
        This plan allows {limit} {what}.{" "}
        {isAdmin ? <Link to="/admin" className="font-medium text-brand-700 hover:underline">Change the plan</Link> : "Contact your provider"} to add more.
      </span>
    </p>
  );
}

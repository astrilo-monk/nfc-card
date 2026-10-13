"""What each plan includes. One table: the API enforces it and the dashboard reads it to show or lock features.

Only admins (the main admin and partner admins) can change a business's plan, on the Admin page. Shop logins never can.
Limits apply to everyone acting on a business, admins included, so what you see is exactly what the shop pays for.
The public QR page is never limited: printed codes keep working whatever the plan.
"""

from fastapi import HTTPException

PLAN_ORDER = ("starter", "growth", "pro")
DEFAULT_PLAN = "starter"

# Feature keys the API checks and the dashboard uses to show a lock.
GOOGLE_REVIEWS = "google_reviews"  # Google Business Profile connect/sync, and the 5-review Places preview
INSIGHTS = "insights"  # Insights page: topic charts, frequent words, AI insights
PDF_REPORTS = "pdf_reports"  # PDF reports (CSV export is in every plan)
SCAN_FUNNEL = "scan_funnel"  # scans -> review options -> Google clicks, on the Overview page
REVIEW_REPLIES = "review_replies"  # drafting and publishing replies to Google reviews

_GROWTH = frozenset({GOOGLE_REVIEWS, INSIGHTS, PDF_REPORTS, SCAN_FUNNEL})

PLANS: dict[str, dict] = {
    "starter": {"label": "Starter", "features": frozenset(), "max_locations": 1, "max_qr_codes": 1,
                "ai_requests_per_day": 300},
    "growth": {"label": "Growth", "features": _GROWTH, "max_locations": 1, "max_qr_codes": 20,
               "ai_requests_per_day": 1000},
    "pro": {"label": "Pro", "features": _GROWTH | {REVIEW_REPLIES}, "max_locations": 3, "max_qr_codes": 50,
            "ai_requests_per_day": 3000},
}

FEATURE_NAMES = {
    GOOGLE_REVIEWS: "Google review sync",
    INSIGHTS: "Insights",
    PDF_REPORTS: "PDF reports",
    SCAN_FUNNEL: "Scan tracking",
    REVIEW_REPLIES: "Review replies",
}


def plan_of(business) -> dict:
    return PLANS.get(business.plan, PLANS[DEFAULT_PLAN])


def has_feature(business, feature: str) -> bool:
    return feature in plan_of(business)["features"]


def lowest_plan_with(feature: str) -> str:
    return next(PLANS[p]["label"] for p in PLAN_ORDER if feature in PLANS[p]["features"])


def _upgrade_error(what: str, needed: str) -> HTTPException:
    return HTTPException(403, f"{what} is part of the {needed} plan. Contact your provider to upgrade.")


def require_feature(business, feature: str) -> None:
    if not has_feature(business, feature):
        raise _upgrade_error(FEATURE_NAMES[feature], lowest_plan_with(feature))


def require_room(business, limit: str, current: int) -> None:
    """Block adding one more location/QR code when the plan's cap is reached."""
    cap = plan_of(business)[limit]
    if current < cap:
        return
    needed = next((PLANS[p]["label"] for p in PLAN_ORDER if PLANS[p][limit] > current), None)
    what = "Another branch" if limit == "max_locations" else "Another QR code"
    if needed is None:
        raise HTTPException(403, f"{what} is over the limit of every plan ({cap}). Contact your provider.")
    raise _upgrade_error(what, needed)


def plan_summary(name: str) -> dict:
    p = PLANS[name]
    return {"id": name, "label": p["label"], "features": sorted(p["features"]), "max_locations": p["max_locations"],
            "max_qr_codes": p["max_qr_codes"], "ai_requests_per_day": p["ai_requests_per_day"]}

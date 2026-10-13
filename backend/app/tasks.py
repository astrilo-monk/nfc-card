"""Maintenance commands for cron / one-off use.

    python -m app.tasks purge       # apply retention rules (run daily)
    python -m app.tasks sync-all    # sync Google reviews for every connected business (run every few hours)
"""

import sys

from sqlalchemy import select

from app import db as dbmod
from app.db import set_tenant
from app.models import Business, GoogleConnection, Job
from app.plans import GOOGLE_REVIEWS, PLANS
from app.services.jobs import purge_expired, run_job


def sync_all() -> None:
    db = dbmod.SessionLocal()
    set_tenant(db, bypass=True)
    try:
        paying = [p for p, spec in PLANS.items() if GOOGLE_REVIEWS in spec["features"]]
        business_ids = db.scalars(select(GoogleConnection.business_id).join(Business, Business.id == GoogleConnection.business_id)
                                  .where(GoogleConnection.status == "active", Business.plan.in_(paying))).all()
        jobs = []
        for bid in business_ids:
            job = Job(business_id=bid, kind="google_sync")
            db.add(job)
            jobs.append(job)
        db.commit()
        pairs = [(j.id, j.business_id) for j in jobs]
    finally:
        db.close()
    for job_id, bid in pairs:
        run_job(job_id, bid)
        print(f"synced business {bid}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "purge":
        print(purge_expired())
    elif cmd == "sync-all":
        sync_all()
    else:
        print(__doc__)
        sys.exit(1)

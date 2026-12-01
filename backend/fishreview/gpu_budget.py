"""Conservative weekly GPU admission, shared by all API instances."""

from datetime import UTC, datetime, timedelta

from google.cloud import firestore

MAX_WEEKLY_GPU_ORE = 5000


def reserve_gpu_run(db, run_id, *, weekly_ore, run_ore, now=None):
    """Consume a full reservation once; never refund an ambiguous launch."""
    if not 0 < run_ore <= weekly_ore <= MAX_WEEKLY_GPU_ORE:
        raise ValueError("Invalid GPU allowance configuration.")
    instant = (now or datetime.now(UTC)).astimezone(UTC)
    date = instant.date()
    monday = date - timedelta(days=date.weekday())
    week = db.collection("gpu_budget_weeks").document(monday.isoformat())
    run = db.collection("gpu_budget_runs").document(run_id)

    @firestore.transactional
    def reserve(transaction):
        previous = run.get(transaction=transaction).to_dict()
        record = week.get(transaction=transaction).to_dict() or {}
        spent = record.get("reserved_ore", 0)
        if previous is not None or not 0 <= spent <= weekly_ore - run_ore:
            return False
        transaction.set(week, {"reserved_ore": spent + run_ore})
        transaction.set(run, {"week": monday.isoformat(), "reserved_ore": run_ore})
        return True

    return reserve(db.transaction())

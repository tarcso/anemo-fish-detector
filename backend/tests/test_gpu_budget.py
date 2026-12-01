from datetime import UTC, datetime
from types import SimpleNamespace

from fishreview.gpu_budget import reserve_gpu_run


def test_gpu_allowance_is_shared_idempotent_and_resets_on_monday(monkeypatch):
    from google.cloud import firestore

    monkeypatch.setattr(firestore, "transactional", lambda function: function)
    records = {}

    class Document:
        def __init__(self, path):
            self.path = path

        def get(self, *, transaction):
            return SimpleNamespace(to_dict=lambda: records.get(self.path))

    class Transaction:
        def set(self, document, value):
            records[document.path] = value

    db = SimpleNamespace(
        collection=lambda name: SimpleNamespace(document=lambda key: Document((name, key))),
        transaction=Transaction,
    )
    sunday = datetime(2026, 11, 29, 23, 59, tzinfo=UTC)
    monday = datetime(2026, 11, 30, tzinfo=UTC)
    assert reserve_gpu_run(db, "first", weekly_ore=5000, run_ore=2500, now=sunday)
    assert not reserve_gpu_run(db, "first", weekly_ore=5000, run_ore=2500, now=sunday)
    assert reserve_gpu_run(db, "second", weekly_ore=5000, run_ore=2500, now=sunday)
    assert not reserve_gpu_run(db, "third", weekly_ore=5000, run_ore=2500, now=sunday)
    assert not reserve_gpu_run(db, "first", weekly_ore=5000, run_ore=2500, now=monday)
    assert reserve_gpu_run(db, "third", weekly_ore=5000, run_ore=2500, now=monday)

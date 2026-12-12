"""Local publication reservations, receipts and engagement samples shared by publishers."""

import argparse
from contextlib import closing
from datetime import date, datetime, timezone
import hashlib
import json
import sqlite3
import uuid

from check_campaign import check_campaign


def add_age_day_option(parser):
    def nonnegative_day(value):
        day = int(value)
        if day < 0:
            raise argparse.ArgumentTypeError("Publication age in days must be zero or greater")
        return day

    parser.add_argument("--age-day", type=nonnegative_day, metavar="N",
                        help="Select the latest sample at publication age N to under N+1 days (0 = first 24 hours)")


def parse_timestamp(value):
    if not isinstance(value, str):
        return None
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"  # Python 3.9 accepts the offset spelling.
    try:
        instant = datetime.fromisoformat(value)
    except ValueError:
        return None
    return instant if instant.tzinfo is not None else None


def require_recent_review(review):
    age = (datetime.now(timezone.utc).date() - date.fromisoformat(review["checked_on"])).days
    if age < 0 or age > 30:
        raise ValueError("Review the current destination rules again and preview for new approval. "
                         "The review must be within the last 30 days and cannot be future-dated.")


def fingerprint(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def with_approval(plan):
    return {**plan, "approval": fingerprint(plan)}


def recorded(db):
    row = db.execute("SELECT * FROM publication WHERE slot = 1").fetchone()
    if row is None:
        raise ValueError("No publication attempt is recorded")
    return row


def prior_receipt(db, approval):
    row = db.execute("SELECT * FROM publication WHERE slot = 1").fetchone()
    if row is not None:
        if row["approval"] == approval and row["receipt"]:
            return json.loads(row["receipt"])
        raise ValueError("Campaign already has a publication attempt. Inspect status.")
    return None


def reserve(db, approval, account, payload):
    # Persist the intent before the external write, then serialize it with recovery.
    attempt = uuid.uuid4().hex
    try:
        with db:
            db.execute("INSERT INTO publication VALUES (1, ?, ?, ?, ?, NULL)",
                       (approval, account, json.dumps(payload), attempt))
    except sqlite3.IntegrityError as error:
        raise ValueError("Campaign already has a publication attempt. Inspect status.") from error
    db.execute("BEGIN IMMEDIATE")
    row = recorded(db)
    if row["attempt"] != attempt or row["receipt"]:
        raise ValueError("Attempt already resolved. Inspect status.")
    return attempt


def save_receipt(db, attempt, receipt):
    with db:
        updated = db.execute("UPDATE publication SET receipt = ? WHERE attempt = ? AND receipt IS NULL",
                             (json.dumps(receipt), attempt))
        if updated.rowcount != 1:
            raise ValueError("Publication changed during reconciliation. Inspect status.")
    return receipt


def record_existing(db, identity, account, target, receipt):
    """A read-only remote lookup can commit the complete local receipt in one transaction."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        existing = prior_receipt(db, identity)
        if existing:
            return existing
        db.execute("INSERT INTO publication VALUES (1, ?, ?, ?, ?, ?)",
                   (identity, account, json.dumps(target), uuid.uuid4().hex, json.dumps(receipt)))
    return receipt


def clear_pending(db, attempt):
    with db:
        deleted = db.execute("DELETE FROM publication WHERE attempt = ? AND receipt IS NULL", (attempt,))
        if deleted.rowcount != 1:
            raise ValueError("No matching pending attempt. Inspect status.")


class CampaignStore:
    def __init__(self, provider, metrics):
        self.provider = provider
        self.filename = provider.lower() + "-distribution.sqlite3"
        self.metrics = metrics  # Column names are constants from the bundled provider.

    def open(self, root, *, create=False, readonly=False):
        path = root / self.filename
        if path.is_symlink():
            raise ValueError("Expected the campaign's own distribution database")
        mode = "ro" if readonly else ("rwc" if create else "rw")
        if not create and not path.is_file():
            raise ValueError(f"No {self.provider} publication has been recorded for this campaign")
        db = sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True)
        db.row_factory = sqlite3.Row
        if create:
            columns = ", ".join(name + " INTEGER NOT NULL" for name in self.metrics)
            # Keep the original DEV database layout, including its JSON payload column.
            db.executescript(f"""
                CREATE TABLE IF NOT EXISTS publication (
                    slot INTEGER PRIMARY KEY CHECK (slot = 1), approval TEXT NOT NULL,
                    account TEXT NOT NULL, article TEXT NOT NULL, attempt TEXT NOT NULL, receipt TEXT
                );
                CREATE TABLE IF NOT EXISTS samples (
                    id INTEGER PRIMARY KEY, observed_at TEXT NOT NULL, {columns}
                );
            """)
        return db

    def confirm_absent(self, root, attempt):
        with closing(self.open(root)) as db:
            clear_pending(db, attempt)
        return {"status": "draft", "action": "Preview again and obtain approval before publishing."}

    def _observation_on_day(self, db, receipt, day):
        published = parse_timestamp(receipt.get("published_at")) if isinstance(receipt, dict) else None
        if published is None:
            return {"sample": None, "sample_note": "Receipt has no publication time with a UTC offset"}
        columns = ", ".join(self.metrics)
        rows = db.execute(f"SELECT observed_at, {columns} FROM samples ORDER BY id DESC")
        selected, selected_age = None, None
        undated = 0
        for row in rows:
            observed = parse_timestamp(row["observed_at"])
            if observed is None:
                undated += 1
                continue
            age = observed - published
            if age.days == day and (selected_age is None or age > selected_age):
                selected, selected_age = dict(row), age
        result = {"sample": selected}
        if selected is None:
            result["sample_note"] = f"No dated sample recorded on publication age day {day}"
        else:
            result["age_seconds"] = selected_age.total_seconds()
        if undated:
            result["undated_samples"] = undated
        return result

    def status(self, root, *, age_day=None):
        draft = {"campaign": str(root), "status": "draft", "receipt": None}
        if age_day is None:
            draft["latest"] = None
        else:
            if type(age_day) is not int or age_day < 0:
                raise ValueError("Publication age in days must be a nonnegative integer")
            draft.update(age_day=age_day, sample=None, sample_note="No recorded publication")
        if not (root / self.filename).exists():
            check_campaign(root)
            return draft
        with closing(self.open(root, readonly=True)) as db:
            row = db.execute("SELECT * FROM publication WHERE slot = 1").fetchone()
            if row is None:
                return draft
            receipt = json.loads(row["receipt"]) if row["receipt"] else None
            state = {"campaign": str(root), "account": row["account"], "status": "published" if receipt else "pending",
                     "attempt": row["attempt"], "receipt": receipt}
            if age_day is None:
                columns = ", ".join(self.metrics)
                sample = db.execute(f"SELECT observed_at, {columns} FROM samples ORDER BY id DESC LIMIT 1").fetchone()
                return {**state, "latest": dict(sample) if sample else None}
            if receipt:
                selection = self._observation_on_day(db, receipt, age_day)
            else:
                selection = {"sample": None, "sample_note": "Publication pending"}
            return {**state, "age_day": age_day, **selection}

    def sample(self, db, counts):
        values = [counts.get(name) for name in self.metrics]
        if any(type(n) is not int or n < 0 for n in values):
            raise ValueError(f"{self.provider} did not return all engagement counts")
        now = datetime.now(timezone.utc).isoformat()
        columns = ", ".join(self.metrics)
        placeholders = ", ".join("?" for _ in values)
        with db:
            db.execute(f"INSERT INTO samples (observed_at, {columns}) VALUES (?, {placeholders})", (now, *values))
        return {"observed_at": now, **counts}

    def compare(self, first, second, *, age_day=None):
        left, right = self.status(first, age_day=age_day), self.status(second, age_day=age_day)
        key = "latest" if age_day is None else "sample"
        for state in (left, right):
            if state[key] is None:
                if age_day is None:
                    raise ValueError("Run metrics on both campaigns before comparing")
                raise ValueError(f"{state['campaign']}: {state['sample_note']}")
        if left["receipt"]["id"] == right["receipt"]["id"]:
            raise ValueError("Choose two different publications")
        delta = {k: right[key][k] - left[key][k] for k in self.metrics}
        return {"first": left, "second": right, "second_minus_first": delta}

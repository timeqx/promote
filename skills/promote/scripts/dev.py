"""Preview, publish and measure a Promote campaign on DEV Community."""

import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import uuid

from check_campaign import check_campaign, check_dev_review, read_output


DB_NAME = "dev-distribution.sqlite3"


class ApiError(ValueError):
    def __init__(self, status):
        self.status = status
        super().__init__(f"DEV returned HTTP {status}")


def api(path, *, key=None, article=None):
    headers = {"accept": "application/vnd.forem.api-v1+json", "user-agent": "Promote"}
    if key:
        headers["api-key"] = key
    body = None
    if article is not None:
        headers["content-type"] = "application/json"
        body = json.dumps({"article": article}).encode()
    with closing(http.client.HTTPSConnection("dev.to", timeout=30)) as conn:
        conn.request("GET" if body is None else "POST", "/api/" + path, body, headers)
        response = conn.getresponse()
        if response.status != (200 if body is None else 201):
            raise ApiError(response.status)
        result = json.load(response)
    if not isinstance(result, dict):
        raise ValueError("DEV returned an unexpected response")
    return result


def preview(root, account):
    check_campaign(root)
    manifest = json.loads(read_output(root, "manifest.json"))
    if "dev" not in manifest["posts"]:
        raise ValueError("This campaign has no DEV draft")
    draft = read_output(root, manifest["posts"]["dev"])
    sections = re.fullmatch(
        r"# Title[ \t]*\n(.*?)\n# Description[ \t]*\n(.*?)\n# Tags[ \t]*\n(.*?)\n# Article[ \t]*\n(.*)",
        draft.lstrip(), re.DOTALL,
    )
    if not sections:
        raise ValueError("Use the DEV draft headings # Title, # Description, # Tags, # Article in that order")
    title, description, tags, body = (value.strip() for value in sections.groups())
    tag_list = [tag.strip() for tag in tags.split(",")] if tags else []
    if not title or "\n" in title or not description or not body:
        raise ValueError("Expected a one-line title, description and nonempty article")
    if body.splitlines()[0].strip() == "---":
        raise ValueError("Move DEV front matter out of the article body before previewing")
    if len(tag_list) > 4 or any(not re.fullmatch(r"[a-zA-Z0-9]+", t) for t in tag_list):
        raise ValueError("Use up to four comma-separated alphanumeric DEV tags")
    account = account.removeprefix("@").lower()
    if not re.fullmatch(r"[a-z0-9_-]+", account):
        raise ValueError("Enter the DEV username for the destination account")
    review = manifest.get("dev_review", {"status": "unverified", "note": "No DEV rules review recorded."})
    check_dev_review(review)
    plan = {"destination": "https://dev.to", "account": account, "timing": "now", "rules_review": review,
            "article": {"title": title, "description": description, "tags": ", ".join(tag_list),
                        "body_markdown": body, "published": True}}
    encoded = json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()
    return {**plan, "approval": hashlib.sha256(encoded).hexdigest()}


def database(root, *, create=False, readonly=False):
    path = root / DB_NAME
    if path.is_symlink():
        raise ValueError("Expected the campaign's own distribution database")
    mode = "ro" if readonly else ("rwc" if create else "rw")
    if not create and not path.is_file():
        raise ValueError("No DEV publication has been recorded for this campaign")
    db = sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True)
    db.row_factory = sqlite3.Row
    if create:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS publication (
                slot INTEGER PRIMARY KEY CHECK (slot = 1), approval TEXT NOT NULL,
                account TEXT NOT NULL, article TEXT NOT NULL, attempt TEXT NOT NULL, receipt TEXT
            );
            CREATE TABLE IF NOT EXISTS samples (
                id INTEGER PRIMARY KEY, observed_at TEXT NOT NULL,
                reactions INTEGER NOT NULL, comments INTEGER NOT NULL
            );
        """)
    return db


def recorded(db):
    row = db.execute("SELECT * FROM publication WHERE slot = 1").fetchone()
    if row is None:
        raise ValueError("No DEV publication attempt is recorded")
    return row


def receipt_for(remote, account, expected_id=None):
    article_id = remote.get("id")
    url = remote.get("url")
    user = remote.get("user")
    if (type(article_id) is not int or article_id <= 0 or
            (expected_id is not None and article_id != expected_id) or
            not isinstance(user, dict) or not isinstance(user.get("username"), str) or
            user["username"].lower() != account or
            not isinstance(url, str) or not url.startswith(f"https://dev.to/{account}/") or
            not remote.get("published_at")):
        raise ValueError("DEV response does not confirm the expected published article and author")
    return {"id": article_id, "url": url, "account": account, "published_at": remote["published_at"]}


def save_receipt(db, attempt, receipt):
    updated = db.execute("UPDATE publication SET receipt = ? WHERE attempt = ? AND receipt IS NULL",
                         (json.dumps(receipt), attempt))
    if updated.rowcount != 1:
        raise ValueError("Publication changed during reconciliation. Check status.")
    db.commit()
    return receipt


def publish(root, account, approval, request=api):
    plan = preview(root, account)
    if approval != plan["approval"]:
        raise ValueError("Approval differs from this article or account. Review a fresh preview.")
    if plan["rules_review"]["status"] != "eligible":
        raise ValueError(f"DEV rules review is {plan['rules_review']['status']}: {plan['rules_review']['note']}")
    account = plan["account"]
    with closing(database(root, create=True)) as db:
        prior = db.execute("SELECT * FROM publication WHERE slot = 1").fetchone()
        if prior:
            if prior["approval"] == approval and prior["receipt"]:
                return json.loads(prior["receipt"])
            raise ValueError("Campaign already has a DEV attempt. Inspect status before continuing.")
        key = os.environ.get("DEV_API_KEY")
        if not key or not key.isascii() or not key.isprintable() or key != key.strip():
            raise ValueError("Set a valid DEV_API_KEY for the approved account")
        identity = request("users/me", key=key)
        if not isinstance(identity.get("username"), str) or identity["username"].lower() != account:
            raise ValueError("DEV_API_KEY belongs to a different account")
        # Commit before sending. A lost connection or process must never replay the POST.
        attempt = uuid.uuid4().hex
        try:
            with db:
                db.execute("INSERT INTO publication VALUES (1, ?, ?, ?, ?, NULL)",
                           (approval, account, json.dumps(plan["article"]), attempt))
        except sqlite3.IntegrityError as error:
            raise ValueError("Another DEV attempt exists. Inspect status.") from error
        # Serialize recovery with the in-flight POST, including the gap after reservation.
        db.execute("BEGIN IMMEDIATE")
        row = recorded(db)
        if row["attempt"] != attempt or row["receipt"]:
            raise ValueError("Attempt already resolved. Check status.")
        try:
            remote = request("articles", key=key, article=plan["article"])
            return save_receipt(db, attempt, receipt_for(remote, account))
        except ApiError as error:
            if error.status in (400, 401, 403, 404, 422, 429):
                with db:
                    db.execute("DELETE FROM publication WHERE slot = 1 AND receipt IS NULL")
                raise
            raise ValueError(f"{error}. Outcome uncertain. Check DEV and reconcile the article ID.") from error
        except (ValueError, OSError, http.client.HTTPException, sqlite3.Error) as error:
            raise ValueError("Outcome uncertain. Check DEV and reconcile the article ID before retrying.") from error


def reconcile(root, article_id, request=api):
    if article_id < 1:
        raise ValueError("Expected a positive DEV article ID")
    with closing(database(root)) as db:
        row = recorded(db)
        if row["receipt"]:
            receipt = json.loads(row["receipt"])
            if receipt["id"] != article_id:
                raise ValueError("A different article is already recorded")
            return receipt
        remote = request(f"articles/{article_id}")
        receipt = receipt_for(remote, row["account"], article_id)
        approved = json.loads(row["article"])
        body = remote.get("body_markdown")
        if (remote.get("title") != approved["title"] or not isinstance(body, str) or
                body.replace("\r\n", "\n").strip() != approved["body_markdown"]):
            raise ValueError("This DEV article does not match the approved title and body")
        return save_receipt(db, row["attempt"], receipt)


def confirm_absent(root, attempt):
    with closing(database(root)) as db, db:
        deleted = db.execute("DELETE FROM publication WHERE attempt = ? AND receipt IS NULL", (attempt,))
        if deleted.rowcount != 1:
            raise ValueError("No matching pending attempt. Inspect status.")
    return {"status": "draft", "action": "Preview again and obtain approval before publishing."}


def latest(db):
    row = db.execute("SELECT observed_at, reactions, comments FROM samples ORDER BY id DESC LIMIT 1").fetchone()
    return dict(row) if row else None


def status(root):
    draft = {"campaign": str(root), "status": "draft", "receipt": None, "latest": None}
    if not (root / DB_NAME).exists():
        check_campaign(root)
        return draft
    with closing(database(root, readonly=True)) as db:
        row = db.execute("SELECT * FROM publication WHERE slot = 1").fetchone()
        if row is None:
            return draft
        receipt = json.loads(row["receipt"]) if row["receipt"] else None
        return {"campaign": str(root), "account": row["account"], "status": "published" if receipt else "pending",
                "attempt": row["attempt"], "receipt": receipt, "latest": latest(db)}


def measure(root, request=api):
    with closing(database(root)) as db:
        row = recorded(db)
        if not row["receipt"]:
            raise ValueError("Reconcile the pending DEV publication before collecting metrics")
        receipt = json.loads(row["receipt"])
        remote = request(f"articles/{receipt['id']}")
        receipt_for(remote, row["account"], receipt["id"])
        reactions, comments = remote.get("public_reactions_count"), remote.get("comments_count")
        if any(type(count) is not int or count < 0 for count in (reactions, comments)):
            raise ValueError("DEV did not return both engagement counts")
        now = datetime.now(timezone.utc).isoformat()
        with db:
            db.execute("INSERT INTO samples (observed_at, reactions, comments) VALUES (?, ?, ?)",
                       (now, reactions, comments))
        return {"observed_at": now, "reactions": reactions, "comments": comments}


def compare(first, second):
    left, right = status(first), status(second)
    if not left["latest"] or not right["latest"]:
        raise ValueError("Run metrics on both campaigns before comparing")
    if left["receipt"]["id"] == right["receipt"]["id"]:
        raise ValueError("Choose two different published articles")
    delta = {k: right["latest"][k] - left["latest"][k] for k in ("reactions", "comments")}
    return {"first": left, "second": right, "second_minus_first": delta}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("preview", "publish", "status", "reconcile", "confirm-absent", "metrics", "compare"):
        cmd = commands.add_parser(name)
        cmd.add_argument("campaign", type=Path)
        if name in ("preview", "publish"):
            cmd.add_argument("--account", required=True)
        if name == "publish":
            cmd.add_argument("--approve", required=True, help="Digest of the explicitly approved preview")
        if name == "reconcile":
            cmd.add_argument("article_id", type=int)
        if name == "confirm-absent":
            cmd.add_argument("--attempt", required=True, help="Pending attempt verified absent on DEV")
        if name == "compare":
            cmd.add_argument("second", type=Path)
    args = parser.parse_args()
    try:
        root = args.campaign.resolve()
        if args.command == "preview":
            result = preview(root, args.account)
        elif args.command == "publish":
            result = publish(root, args.account, args.approve)
        elif args.command == "status":
            result = status(root)
        elif args.command == "reconcile":
            result = reconcile(root, args.article_id)
        elif args.command == "confirm-absent":
            result = confirm_absent(root, args.attempt)
        elif args.command == "metrics":
            result = measure(root)
        else:
            result = compare(root, args.second.resolve())
        print(json.dumps(result, indent=2))
    except (ValueError, OSError, http.client.HTTPException, sqlite3.Error) as error:
        parser.exit(1, f"DEV distribution: {error}\n")


if __name__ == "__main__":
    main()

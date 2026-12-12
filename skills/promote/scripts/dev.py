"""Preview, publish and measure a Promote campaign on DEV Community."""

import argparse
from contextlib import closing
import http.client
import json
import os
from pathlib import Path
import re
import sqlite3
import sys

from check_campaign import check_campaign, check_review, read_output
from distribution import (CampaignStore, add_age_day_option, clear_pending, prior_receipt, recorded,
                          require_recent_review, reserve, save_receipt, with_approval)

store = CampaignStore("DEV", ("reactions", "comments"))
DB_NAME = store.filename
database = store.open
confirm_absent = store.confirm_absent
status = store.status
compare = store.compare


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
    check_review(review, "dev")
    plan = {"destination": "https://dev.to", "account": account, "timing": "now", "rules_review": review,
            "article": {"title": title, "description": description, "tags": ", ".join(tag_list),
                        "body_markdown": body, "published": True}}
    return with_approval(plan)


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


def publish(root, account, approval, request=api):
    plan = preview(root, account)
    if approval != plan["approval"]:
        raise ValueError("Approval differs from this article or account. Review a fresh preview.")
    if plan["rules_review"]["status"] != "eligible":
        raise ValueError(f"DEV rules review is {plan['rules_review']['status']}: {plan['rules_review']['note']}")
    account = plan["account"]
    with closing(database(root, create=True)) as db:
        prior = prior_receipt(db, approval)
        if prior:
            return prior
        require_recent_review(plan["rules_review"])
        key = os.environ.get("DEV_API_KEY")
        if not key or not key.isascii() or not key.isprintable() or key != key.strip():
            raise ValueError("Set a valid DEV_API_KEY for the approved account")
        identity = request("users/me", key=key)
        if not isinstance(identity.get("username"), str) or identity["username"].lower() != account:
            raise ValueError("DEV_API_KEY belongs to a different account")
        attempt = reserve(db, approval, account, plan["article"])
        try:
            remote = request("articles", key=key, article=plan["article"])
            return save_receipt(db, attempt, receipt_for(remote, account))
        except ApiError as error:
            if error.status in (400, 401, 403, 404, 422, 429):
                clear_pending(db, attempt)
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


def measure(root, request=api):
    with closing(database(root)) as db:
        row = recorded(db)
        if not row["receipt"]:
            raise ValueError("Reconcile the pending DEV publication before collecting metrics")
        receipt = json.loads(row["receipt"])
        remote = request(f"articles/{receipt['id']}")
        receipt_for(remote, row["account"], receipt["id"])
        return store.sample(db, {"reactions": remote.get("public_reactions_count"),
                                 "comments": remote.get("comments_count")})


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
            add_age_day_option(cmd)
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
            result = compare(root, args.second.resolve(), age_day=args.age_day)
        print(json.dumps(result, indent=2))
    except (ValueError, OSError, http.client.HTTPException, sqlite3.Error) as error:
        parser.exit(1, f"DEV distribution: {error}\n")


if __name__ == "__main__":
    main()

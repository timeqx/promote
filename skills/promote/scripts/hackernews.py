"""Prepare a manual Hacker News handoff and measure stories through the public read-only API."""

import argparse
from contextlib import closing
from datetime import datetime, timezone
from html import unescape
import http.client
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlsplit, urlunsplit

from check_campaign import check_campaign, read_output
from distribution import CampaignStore, add_age_day_option, fingerprint, prior_receipt, record_existing, recorded


store = CampaignStore("HackerNews", ("score", "comments"))


def campaign(root):
    check_campaign(root)
    manifest = json.loads(read_output(root, "manifest.json"))
    if "hackernews" not in manifest["posts"]:
        raise ValueError("This campaign has no Hacker News selection")
    return manifest


def handoff(root):
    manifest = campaign(root)
    review = manifest.get("hackernews_review", {"status": "unverified", "note": "No HN rules review recorded."})
    return {"project": manifest["project"], "private_reference": manifest["posts"]["hackernews"],
            "rules_review": review,
            "instructions": "The maker writes the title, submission and comments personally.",
            "manual_form": "https://news.ycombinator.com/submit" if review["status"] == "eligible" else None}


def item_id(value):
    match = re.fullmatch(r"(?:https://news\.ycombinator\.com/item\?id=)?([1-9][0-9]{0,18})", str(value))
    if not match:
        raise ValueError("Expected a positive HN item ID or its canonical https://news.ycombinator.com/item?id= URL")
    return int(match[1])


def fetch_item(number):
    with closing(http.client.HTTPSConnection("hacker-news.firebaseio.com", timeout=30)) as conn:
        conn.request("GET", f"/v0/item/{item_id(number)}.json", headers={"User-Agent": "Promote"})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f"Hacker News returned HTTP {response.status}")
        return json.load(response)


def source_url(value):
    if not isinstance(value, str) or not value.isprintable() or any(c.isspace() for c in value) or "\\" in value:
        raise ValueError("Expected an HTTP(S) story source URL")
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None:
        raise ValueError("Expected an HTTP(S) story source URL without credentials")
    host = parts.hostname.lower()
    if ":" in host:
        host = f"[{host}]"
    if parts.port is not None and parts.port != {"http": 80, "https": 443}[parts.scheme]:
        host += f":{parts.port}"
    return urlunsplit((parts.scheme, host, parts.path or "/", parts.query, parts.fragment))


def receipt_for(story, target):
    if (not isinstance(story, dict) or type(story.get("id")) is not int or story["id"] != target["id"]
            or story.get("type") != "story" or story.get("dead") or story.get("deleted")):
        raise ValueError("HN did not return a visible story with this ID")
    if story.get("by") != target["account"]:
        raise ValueError("HN story author differs from the expected account (case-sensitive)")
    title = story.get("title")
    if not isinstance(title, str) or not title.strip():
        raise ValueError("HN story has no title")
    title = unescape(title)
    if "source_url" in target:
        if source_url(story.get("url")) != target["source_url"]:
            raise ValueError("HN story source differs from the expected campaign URL")
    elif story.get("url") or title != target["text_title"] or not isinstance(story.get("text"), str) or not story["text"].strip():
        raise ValueError("Expected a text story with the supplied human-written title")
    when = story.get("time")
    if type(when) is not int or when <= 0:
        raise ValueError("HN did not supply a valid publication time")
    try:
        published = datetime.fromtimestamp(when, timezone.utc).isoformat()
    except (OverflowError, OSError, ValueError) as error:
        raise ValueError("HN returned an out-of-range publication time") from error
    return {**target, "title": title, "published_at": published,
            "url": f"https://news.ycombinator.com/item?id={target['id']}"}


def track(root, item, account, *, url=None, text_title=None, fetch=fetch_item):
    campaign(root)
    if not account or not account.isprintable() or any(c.isspace() for c in account):
        raise ValueError("Expected the exact HN author login")
    if (url is None) == (text_title is None):
        raise ValueError("Supply the expected source URL or the exact title of a text story")
    target = {"id": item_id(item), "account": account}
    if url is not None:
        target["source_url"] = source_url(url)
    elif isinstance(text_title, str) and text_title.strip() and text_title.isprintable():
        target["text_title"] = text_title
    else:
        raise ValueError("Expected the human-written title as displayed on HN")
    identity = fingerprint(target)
    if (root / store.filename).exists():
        with closing(store.open(root, readonly=True)) as db:
            existing = prior_receipt(db, identity)
            if existing:
                return existing
    receipt = receipt_for(fetch(target["id"]), target)
    with closing(store.open(root, create=True)) as db:
        return record_existing(db, identity, account, target, receipt)


def measure(root, fetch=fetch_item):
    with closing(store.open(root)) as db:
        row = recorded(db)
        if not row["receipt"]:
            raise ValueError("Track a published HN story before collecting metrics")
        target = json.loads(row["article"])
        story = fetch(target["id"])
        receipt_for(story, target)
        return store.sample(db, {"score": story.get("score"), "comments": story.get("descendants")})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("handoff", "track", "status", "metrics", "compare"):
        cmd = commands.add_parser(name)
        cmd.add_argument("campaign", type=Path)
        if name == "track":
            cmd.add_argument("item", help="Public story ID or HN permalink")
            cmd.add_argument("--account", required=True)
            evidence = cmd.add_mutually_exclusive_group(required=True)
            evidence.add_argument("--source-url", help="Expected original URL of a link story")
            evidence.add_argument("--text-title", help="Exact human-written title of a text story")
        elif name == "compare":
            cmd.add_argument("second", type=Path)
            add_age_day_option(cmd)
    args = parser.parse_args()
    try:
        root = args.campaign.resolve()
        if args.command == "handoff":
            result = handoff(root)
        elif args.command == "track":
            result = track(root, args.item, args.account, url=args.source_url, text_title=args.text_title)
        elif args.command == "status":
            result = store.status(root)
        elif args.command == "metrics":
            result = measure(root)
        else:
            result = store.compare(root, args.second.resolve(), age_day=args.age_day)
        print(json.dumps(result, indent=2))
    except (ValueError, OSError, http.client.HTTPException, sqlite3.Error) as error:
        parser.exit(1, f"Hacker News distribution: {error}\n")


if __name__ == "__main__":
    main()

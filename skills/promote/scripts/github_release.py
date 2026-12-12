"""Preview, publish and measure a campaign's GitHub release announcement."""

import argparse
from contextlib import closing
import http.client
import json
import os
from pathlib import Path
import re
import sqlite3
from urllib.parse import quote

from check_campaign import check_campaign, read_output
from distribution import (CampaignStore, add_age_day_option, clear_pending, prior_receipt, record_existing,
                          recorded, require_recent_review, reserve, save_receipt, with_approval)


store = CampaignStore("GitHub", ("reactions", "asset_downloads"))
SHA = re.compile(r"[0-9a-fA-F]{40}")


class ApiError(ValueError):
    def __init__(self, status):
        self.status = status
        super().__init__(f"GitHub returned HTTP {status}")


def api(path, *, token=None, payload=None):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "Promote",
               "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = "Bearer " + token
    body = None
    if payload is not None:
        body = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    with closing(http.client.HTTPSConnection("api.github.com", timeout=30)) as conn:
        conn.request("GET" if body is None else "POST", path, body, headers)
        response = conn.getresponse()
        if response.status != (200 if body is None else 201):
            raise ApiError(response.status)
        return json.load(response)


def token_for(*, required=False):
    token = os.environ.get("GITHUB_TOKEN")
    if not token and not required:
        return None
    if not token or not token.isascii() or not token.isprintable() or any(c.isspace() for c in token):
        raise ValueError("Set a valid GITHUB_TOKEN for the intended GitHub account")
    return token


def preview(root, repository, account, prerelease=False):
    check_campaign(root)
    manifest = json.loads(read_output(root, "manifest.json"))
    if "github" not in manifest["posts"] or not manifest["release"]:
        raise ValueError("Select a GitHub draft and a named release for this campaign")
    if (not re.fullmatch(r"[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+", repository)
            or repository.split("/")[1] in (".", "..")):
        raise ValueError("Expected a GitHub destination in OWNER/REPO format")
    repository = repository.lower()
    account = account.removeprefix("@").lower()
    if not re.fullmatch(r"[a-z0-9_-]+(?:\[bot\])?", account):
        raise ValueError("Expected a GitHub login")
    release = manifest["release"]
    tag = release["label"]
    if not tag.isprintable() or any(part in ("", ".", "..") for part in tag.split("/")):
        raise ValueError("Invalid release tag")
    commit = release.get("commit")
    if commit is None:
        matches = set(re.findall(r"(?<![0-9a-f])([0-9a-f]{40})(?![0-9a-f])", release["source"].lower()))
        if len(matches) == 1:
            commit = matches.pop()
    if not isinstance(commit, str) or not SHA.fullmatch(commit):
        raise ValueError("Record the verified full Git commit SHA in release.commit")
    text = read_output(root, "posts/github.md")
    parts = re.fullmatch(r"# Release title[ \t]*\n(.*?)\n# Announcement body[ \t]*\n(.*)", text.lstrip(), re.DOTALL)
    if not parts:
        raise ValueError("Use # Release title followed by # Announcement body in posts/github.md")
    title, body = parts[1].strip(), parts[2].strip("\n")
    if not title or "\n" in title or not body.strip():
        raise ValueError("Expected a one-line release title and nonempty announcement")
    review = manifest.get("github_review", {"status": "unverified", "note": "No repository review recorded."})
    if review["status"] != "unverified" and review["repository"].lower() != repository:
        raise ValueError("The destination differs from the reviewed GitHub repository")
    return with_approval({"repository": repository, "account": account, "timing": "now", "rules_review": review,
                          "payload": {"tag_name": tag, "target_commitish": commit.lower(), "name": title,
                                      "body": body, "draft": False, "prerelease": prerelease, "make_latest": "false"}})


def verify_tag(plan, request, token):
    base = "/repos/" + plan["repository"]
    tag = plan["payload"]["tag_name"]
    ref = request(f"{base}/git/ref/tags/{quote(tag, safe='/')}", token=token)
    if not isinstance(ref, dict) or ref.get("ref") != "refs/tags/" + tag:
        raise ValueError("GitHub did not return the exact reviewed tag")
    obj = ref.get("object")
    seen = set()
    while isinstance(obj, dict) and obj.get("type") == "tag":
        sha = obj.get("sha")
        if not isinstance(sha, str) or not SHA.fullmatch(sha) or sha in seen:
            raise ValueError("Invalid annotated tag chain")
        seen.add(sha)
        nested = request(f"{base}/git/tags/{sha}", token=token)
        obj = nested.get("object") if isinstance(nested, dict) else None
    if not isinstance(obj, dict) or obj.get("type") != "commit" or obj.get("sha") != plan["payload"]["target_commitish"]:
        raise ValueError("The remote tag does not point to the reviewed commit")


def by_tag(plan, request, token):
    path = "/repos/{}/releases/tags/{}".format(plan["repository"], quote(plan["payload"]["tag_name"], safe=""))
    return request(path, token=token)


def receipt_for(remote, plan):
    payload = plan["payload"]
    if not isinstance(remote, dict):
        raise ValueError("Expected a GitHub release object")
    release_id = remote.get("id")
    base = f"https://api.github.com/repos/{plan['repository']}/releases/"
    author = remote.get("author")
    if (type(release_id) is not int or release_id <= 0 or str(remote.get("url")).lower() != base + str(release_id)
            or not isinstance(author, dict) or not isinstance(author.get("login"), str)
            or author["login"].lower() != plan["account"]
            or remote.get("draft") is not False or not remote.get("published_at")
            or remote.get("prerelease") is not payload["prerelease"] or remote.get("tag_name") != payload["tag_name"]
            or remote.get("name") != payload["name"] or not isinstance(remote.get("body"), str)
            or remote["body"].replace("\r\n", "\n").strip("\n") != payload["body"]):
        raise ValueError("Published GitHub release differs from the reviewed destination, author, tag or notes")
    return {"id": release_id, "repository": plan["repository"], "account": plan["account"],
            "tag": payload["tag_name"], "commit": payload["target_commitish"], "published_at": remote["published_at"],
            "url": f"https://github.com/{plan['repository']}/releases/tag/{quote(payload['tag_name'], safe='')}"}


def publish(root, repository, account, approval, prerelease=False, request=api):
    plan = preview(root, repository, account, prerelease)
    if plan["approval"] != approval:
        raise ValueError("Approval differs from this preview. Review the current release.")
    if plan["rules_review"]["status"] != "eligible":
        raise ValueError("GitHub publication requires an eligible review for this repository")
    with closing(store.open(root, create=True)) as db:
        prior = prior_receipt(db, approval)
        if prior:
            return prior
        require_recent_review(plan["rules_review"])
        token = token_for(required=True)
        identity = request("/user", token=token)
        if (not isinstance(identity, dict) or not isinstance(identity.get("login"), str)
                or identity["login"].lower() != plan["account"]):
            raise ValueError("GITHUB_TOKEN belongs to a different account")
        try:
            by_tag(plan, request, token)
        except ApiError as error:
            if error.status != 404:
                raise
        else:
            raise ValueError("GitHub already has a release for this tag. Use track for matching published notes.")
        verify_tag(plan, request, token)
        attempt = reserve(db, approval, plan["account"], plan)
        try:
            remote = request("/repos/" + plan["repository"] + "/releases", token=token, payload=plan["payload"])
        except ApiError as error:
            if error.status in (400, 401, 403, 404, 422, 429):
                clear_pending(db, attempt)
                raise
            raise ValueError(f"{error}. Outcome uncertain. Reconcile before retrying.") from error
        except (ValueError, OSError, http.client.HTTPException) as error:
            raise ValueError("GitHub publication outcome uncertain. Reconcile before retrying.") from error
        try:
            receipt = receipt_for(remote, plan)
            verify_tag(plan, request, token)
            return save_receipt(db, attempt, receipt)
        except (ValueError, OSError, http.client.HTTPException, sqlite3.Error) as error:
            raise ValueError(f"GitHub responded but the release could not be confirmed. Reconcile: {error}") from error


def attach(root, plan=None, request=api):
    """Track matching published notes, or reconcile a reserved attempt from its saved preview."""
    with closing(store.open(root, create=plan is not None)) as db:
        if plan is None:
            row = recorded(db)
            if row["receipt"]:
                return json.loads(row["receipt"])
            plan = json.loads(row["article"])
            attempt = row["attempt"]
        else:
            existing = prior_receipt(db, plan["approval"])
            if existing:
                return existing
            attempt = None
        token = token_for()
        verify_tag(plan, request, token)
        receipt = receipt_for(by_tag(plan, request, token), plan)
        if attempt is None:
            return record_existing(db, plan["approval"], plan["account"], plan, receipt)
        return save_receipt(db, attempt, receipt)


def paged_counts(path, request, token, field=None):
    seen = set()
    total = 0
    page = 1
    while True:
        items = request(f"{path}?per_page=100&page={page}", token=token)
        if not isinstance(items, list):
            raise ValueError("Expected a GitHub result page")
        for item in items:
            item_id = item.get("id") if isinstance(item, dict) else None
            if type(item_id) is not int or item_id <= 0 or item_id in seen:
                raise ValueError("GitHub returned an invalid or repeated item. Refresh the sample.")
            seen.add(item_id)
            count = item.get(field) if field else 1
            if type(count) is not int or count < 0:
                raise ValueError("GitHub did not return an asset download count")
            total += count
        if len(items) < 100:
            return total
        page += 1


def measure(root, request=api):
    with closing(store.open(root)) as db:
        row = recorded(db)
        if not row["receipt"]:
            raise ValueError("Reconcile the pending release before collecting metrics")
        receipt = json.loads(row["receipt"])
        path = f"/repos/{receipt['repository']}/releases/{receipt['id']}"
        token = token_for()
        remote = request(path, token=token)
        if (not isinstance(remote, dict) or remote.get("id") != receipt["id"] or remote.get("draft") is not False
                or remote.get("tag_name") != receipt["tag"] or str(remote.get("url")).lower() != "https://api.github.com" + path):
            raise ValueError("GitHub did not confirm the recorded release")
        summary = remote.get("reactions")
        reactions = summary.get("total_count") if isinstance(summary, dict) else None
        if reactions is None:
            reactions = paged_counts(path + "/reactions", request, token)
        downloads = paged_counts(path + "/assets", request, token, "download_count")
        return store.sample(db, {"reactions": reactions, "asset_downloads": downloads})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("preview", "publish", "track", "reconcile", "confirm-absent", "status", "metrics", "compare"):
        cmd = commands.add_parser(name)
        cmd.add_argument("campaign", type=Path)
        if name in ("preview", "publish", "track"):
            cmd.add_argument("--repo", required=True)
            cmd.add_argument("--account", required=True)
            cmd.add_argument("--prerelease", action="store_true")
        if name == "publish":
            cmd.add_argument("--approve", required=True)
        if name == "confirm-absent":
            cmd.add_argument("--attempt", required=True)
        if name == "compare":
            cmd.add_argument("second", type=Path)
            add_age_day_option(cmd)
    args = parser.parse_args()
    root = args.campaign.resolve()
    try:
        if args.command == "preview":
            result = preview(root, args.repo, args.account, args.prerelease)
        elif args.command == "publish":
            result = publish(root, args.repo, args.account, args.approve, args.prerelease)
        elif args.command == "track":
            result = attach(root, preview(root, args.repo, args.account, args.prerelease))
        elif args.command == "reconcile":
            result = attach(root)
        elif args.command == "confirm-absent":
            result = store.confirm_absent(root, args.attempt)
        elif args.command == "metrics":
            result = measure(root)
        elif args.command == "compare":
            result = store.compare(root, args.second.resolve(), age_day=args.age_day)
        else:
            result = store.status(root)
        print(json.dumps(result, indent=2))
    except (ValueError, OSError, http.client.HTTPException, sqlite3.Error) as error:
        parser.exit(1, f"GitHub distribution: {error}\n")


if __name__ == "__main__":
    main()

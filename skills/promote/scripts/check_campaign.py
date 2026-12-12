"""Check a Promote draft package. Reads local output only."""

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit


OPTIONS = json.loads(Path(__file__).with_name("options.json").read_text(encoding="utf-8"))


def has_text(value):
    return isinstance(value, str) and bool(value.strip())


def check_review(review, platform):
    field = platform + "_review"
    if not isinstance(review, dict) or review.get("status") not in (
        "eligible", "conditional", "excluded", "unverified"
    ) or not has_text(review.get("note")):
        raise ValueError(f"{field} needs a destination status and a review note")
    if review["status"] != "unverified":
        source = urlsplit(review.get("source") if isinstance(review.get("source"), str) else "")
        if source.scheme != "https" or not source.netloc or source.path in ("", "/"):
            raise ValueError(f"{field} needs a direct rules URL")
        if platform == "dev" and source.netloc != "dev.to":
            raise ValueError("dev_review needs a direct DEV rules URL")
        if platform == "github" and not has_text(review.get("repository")):
            raise ValueError("github_review needs the reviewed owner/repository")
        if platform == "hackernews" and (source.netloc != "news.ycombinator.com" or
                source.path not in ("/newsguidelines.html", "/showhn.html")):
            raise ValueError("hackernews_review needs an official HN or Show HN guidelines URL")
        try:
            date.fromisoformat(review["checked_on"])
        except (ValueError, TypeError, KeyError) as error:
            raise ValueError(f"{field} needs an ISO review date") from error


def read_output(root, name):
    path = (root / name).resolve()
    if root not in path.parents or not path.is_file():
        raise ValueError(f"Expected a file inside the campaign: {name}")
    content = path.read_text(encoding="utf-8-sig")
    if not content.strip():
        raise ValueError(f"Empty campaign file: {name}")
    return content


def check_source_evidence(manifest, drafts, source_repo):
    if "source_evidence" not in manifest and source_repo is None:
        return
    entries = manifest.get("source_evidence")
    if not isinstance(entries, list) or not entries:
        raise ValueError("Expected source_evidence with at least one cited draft claim")
    release = manifest["release"] or {}
    commit = release.get("commit", release.get("source"))
    full_sha = r"(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})"
    if not isinstance(commit, str) or not re.fullmatch(full_sha, commit):
        raise ValueError("Source evidence needs a full release commit hash")
    if re.fullmatch(full_sha, release["source"]) and release["source"].lower() != commit.lower():
        raise ValueError("Source evidence commit differs from the release source")

    sources = {}
    if source_repo is not None:
        # A partial clone must report missing evidence without fetching from its remote.
        git_env = {**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": ""}
        git = ["git", "--no-replace-objects", "cat-file"]
        kind = subprocess.run([*git, "-t", commit], cwd=source_repo, env=git_env, capture_output=True)
        if kind.returncode or kind.stdout.strip() != b"commit":
            raise ValueError(f"Release commit {commit} is unavailable in {source_repo}")
    for index, entry in enumerate(entries, start=1):
        label = f"source_evidence entry {index}"
        if not isinstance(entry, dict) or not all(has_text(entry.get(key)) for key in
                                                  ("draft", "claim", "source_path", "excerpt")):
            raise ValueError(f"{label} needs a draft, claim, source_path and excerpt")
        draft, path = entry["draft"], entry["source_path"]
        if draft not in drafts or entry["claim"].replace("\r\n", "\n") not in drafts[draft]:
            raise ValueError(f"{label}: claim missing from registered draft {draft}")
        if (any(part in ("", ".", "..") for part in path.split("/"))
                or "\\" in path or "\x00" in path or re.match(r"^[A-Za-z]:", path)):
            raise ValueError(f"{label}: expected a repository-relative source_path")
        if source_repo is None:
            continue
        if path not in sources:
            blob = subprocess.run([*git, "blob", f"{commit}:{path}"],
                                  cwd=source_repo, env=git_env, capture_output=True)
            if blob.returncode:
                raise ValueError(f"{label}: missing source file {path} at {commit}")
            sources[path] = blob.stdout.replace(b"\r\n", b"\n")
        if entry["excerpt"].replace("\r\n", "\n").encode("utf-8") not in sources[path]:
            raise ValueError(f"{label}: excerpt missing from {path} at {commit}")


def check_campaign(directory, *, source_repo=None):
    root = Path(directory).resolve()
    manifest = json.loads(read_output(root, "manifest.json"))
    if not isinstance(manifest, dict):
        raise ValueError("manifest.json must contain an object")
    version = manifest.get("schema_version")
    if type(version) is not int or version != 1:
        raise ValueError("Expected schema_version 1")
    if manifest.get("status") != "draft" or not has_text(manifest.get("project")):
        raise ValueError("Expected a project name and draft status")
    if "release" not in manifest:
        raise ValueError("Expected release metadata or null")
    release = manifest["release"]
    if release is not None and (
        not isinstance(release, dict)
        or not all(has_text(release.get(key)) for key in ("label", "source"))
    ):
        raise ValueError("A named release needs both a label and a source")

    video = manifest.get("video")
    if not isinstance(video, dict) or not has_text(video.get("note")):
        raise ValueError("Expected video metadata with a verification or fallback note")
    mode, outcome = video.get("mode"), video.get("outcome")
    if not has_text(mode) or outcome not in OPTIONS["video_modes"].get(mode, ()):
        raise ValueError(f"Invalid video mode and outcome: {mode!r}, {outcome!r}")
    if outcome in ("existing", "generated"):
        if not has_text(video.get("reference")):
            raise ValueError("Existing and generated videos need a media reference")
    elif "reference" not in video or video["reference"] is not None:
        raise ValueError("A campaign without video needs a null media reference")

    read_output(root, "brief.md")
    read_output(root, "distribution.md")
    if "strategy" in manifest:
        if manifest["strategy"] != "strategy.md":
            raise ValueError("Expected strategy.md for the launch strategy")
        read_output(root, "strategy.md")
    posts = manifest.get("posts")
    if not isinstance(posts, dict) or not posts:
        raise ValueError("Expected at least one platform in posts")
    for platform in ("dev", "github", "hackernews"):
        field = platform + "_review"
        if field in manifest:
            if platform not in posts:
                raise ValueError(f"{field} requires a {platform} draft")
            check_review(manifest[field], platform)
    registered = {}
    for platform, filename in posts.items():
        if platform not in OPTIONS["platforms"] or filename != f"posts/{platform}.md":
            raise ValueError(f"Invalid platform or draft path: {platform!r}, {filename!r}")
        registered[filename] = read_output(root, filename)
    if "reddit_drafts" in manifest:
        drafts = manifest["reddit_drafts"]
        if "reddit" not in posts or not isinstance(drafts, dict) or not drafts:
            raise ValueError("reddit_drafts requires a Reddit index and community entries")
        bodies = set()
        for name, review in drafts.items():
            if not re.fullmatch(r"[a-z0-9_]{2,21}", name):
                raise ValueError(f"Invalid subreddit name: {name}")
            check_review(review, "reddit")
            filename = f"posts/reddit/{name}.md"
            if review.get("path") != filename or review["status"] == "excluded":
                raise ValueError(f"Invalid draft for r/{name}")
            if review["status"] != "unverified":
                source = urlsplit(review["source"])
                if (source.netloc not in ("www.reddit.com", "old.reddit.com", "reddit.com")
                        or not source.path.lower().startswith((f"/r/{name}/", f"/mod/{name}/"))):
                    raise ValueError(f"Expected a review source for r/{name}")
            registered[filename] = read_output(root, filename)
            body = " ".join(registered[filename].casefold().split())
            if body in bodies:
                raise ValueError("Each subreddit needs its own draft")
            bodies.add(body)
    for path in (root / "posts").rglob("*.md"):
        if path.relative_to(root).as_posix() not in registered:
            raise ValueError(f"Draft missing from manifest: {path.name}")
    check_source_evidence(manifest, registered, source_repo)
    return len(posts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", help="Campaign directory containing manifest.json")
    parser.add_argument("--source-repo", type=Path, help="Verify cited excerpts at the release commit in this local Git repository")
    args = parser.parse_args()
    try:
        count = check_campaign(args.directory, source_repo=args.source_repo)
    except (ValueError, OSError, RuntimeError) as error:
        print(f"Invalid campaign: {error}", file=sys.stderr)
        return 1
    print(f"Valid draft package ({count} platform{'s' if count != 1 else ''}).")
    if args.source_repo is not None:
        print("Cited draft text and source excerpts matched at the recorded commit.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

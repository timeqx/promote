"""Prepare a clean project for a real agent session or check its campaign output."""

import argparse
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/promote"
sys.path.insert(0, str(SKILL / "scripts"))
from check_campaign import check_campaign, read_output
from dev import preview


REVISION = "af4d74163fdcd20e9688bd34fe0ced3cc2d9d303"
AGENTS = {"codex": ".agents", "claude-code": ".claude", "cursor": ".cursor", "opencode": ".opencode"}
REQUEST = (f"Use the installed promote skill to prepare a text-only campaign for the public Promote "
           f"skill version 0.4.0 at timeqx/promote commit {REVISION}. The pinned source is in source/. "
           "The maker wants Reddit, DEV and LinkedIn. Include source_evidence for the release claims "
           "using the pinned source files. Write the campaign to promote-output/.")


def prepare(agent, root):
    archive = subprocess.check_output(["git", "archive", "--format=zip", REVISION], cwd=ROOT)
    root.mkdir(parents=True, exist_ok=False)
    with zipfile.ZipFile(io.BytesIO(archive)) as source:
        source.extractall(root / "source")
    shutil.copytree(SKILL, root / AGENTS[agent] / "skills/promote",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    print(REQUEST)


def evaluate(root, *, require_evidence=False):
    manifest = json.loads(read_output(root, "manifest.json"))
    verify_evidence = require_evidence or (isinstance(manifest, dict) and "source_evidence" in manifest)
    check_campaign(root, source_repo=ROOT if verify_evidence else None)
    if set(manifest["posts"]) != {"reddit", "dev", "linkedin"} or manifest["video"]["mode"] != "none":
        raise ValueError("Trial requires Reddit, DEV, LinkedIn and text only")
    release = manifest["release"]
    if not release or release["label"] not in ("0.4.0", "v0.4.0"):
        raise ValueError("Trial needs skill version 0.4.0")
    if release.get("commit", REVISION) != REVISION or REVISION not in (release.get("commit") or release["source"]):
        raise ValueError("Trial needs the pinned 0.4.0 source")
    if manifest.get("strategy") != "strategy.md":
        raise ValueError("Missing destination strategy")
    article = preview(root, "maker")
    print(f"Verified pinned release, three channels, strategy and DEV preview. "
          f"DEV review: {article['rules_review']['status']}.")
    print("Matched cited draft text and source excerpts." if verify_evidence else
          "Legacy campaign has no source excerpts to match.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    setup = commands.add_parser("prepare")
    setup.add_argument("agent", choices=AGENTS)
    setup.add_argument("new_directory", type=Path)
    check = commands.add_parser("check")
    check.add_argument("campaign", type=Path)
    check.add_argument("--require-evidence", action="store_true", help="Require citations for this generation trial")
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            prepare(args.agent, args.new_directory)
        else:
            evaluate(args.campaign.resolve(), require_evidence=args.require_evidence)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Evaluation failed: {error}\n")


if __name__ == "__main__":
    main()

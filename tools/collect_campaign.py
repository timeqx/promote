"""Materialize a read-only agent's final JSON as a validated release campaign."""

import argparse
import json
from pathlib import Path
import re
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/promote/scripts"))
from check_campaign import OPTIONS, check_campaign


def collect(response, context, output, *, source_repo=None):
    release = context["release"]
    manifest = response["manifest"]
    draft_release = manifest.get("release")
    if not isinstance(draft_release, dict) or any(draft_release.get(key) != release[key]
                                                  for key in ("label", "source")):
        raise ValueError("The campaign must identify the exact tag and commit from the context")
    if "commit" in draft_release and draft_release["commit"] != release["source"]:
        raise ValueError("Campaign commit differs from the release context")
    if manifest.get("strategy") != "strategy.md":
        raise ValueError("Missing launch strategy")
    if manifest.get("video", {}).get("mode") != "none":
        raise ValueError("This runner produces text-only campaigns")
    selected = context["defaults"]["platforms"]
    if selected and set(manifest["posts"]) != set(selected):
        raise ValueError("Campaign platforms differ from the project defaults")

    files = response["files"]
    allowed = {"brief.md", "distribution.md", "strategy.md"}
    allowed.update(f"posts/{name}.md" for name in OPTIONS["platforms"])
    if not isinstance(files, dict):
        raise ValueError("Expected a map of campaign filenames to Markdown")
    if output.exists():
        raise ValueError("Choose a fresh campaign output directory")
    with tempfile.TemporaryDirectory(dir=output.parent) as staging:
        root = Path(staging) / "campaign"
        root.mkdir()
        for name, content in files.items():
            if name not in allowed and not re.fullmatch(r"posts/reddit/[a-z0-9_]{2,21}\.md", name):
                raise ValueError(f"Unexpected campaign file: {name}")
            path = root / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text(content, encoding="utf-8")
        (root / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        check_campaign(root, source_repo=source_repo)
        root.rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("response", "context", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--source-repo", type=Path, help="Require source evidence from this release checkout")
    args = parser.parse_args()
    try:
        collect(json.loads(args.response.read_text(encoding="utf-8")),
                json.loads(args.context.read_text(encoding="utf-8")), args.output, source_repo=args.source_repo)
    except (ValueError, TypeError, AttributeError, KeyError, OSError) as error:
        parser.exit(1, f"Could not collect generated campaign: {error}\n")


if __name__ == "__main__":
    main()

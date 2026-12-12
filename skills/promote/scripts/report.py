"""Summarize local campaign receipts, latest engagement and attributed traffic."""

import argparse
from datetime import date, timedelta
import json
from pathlib import Path
import re
import sqlite3
import sys

from check_campaign import check_campaign, has_text, read_output
from dev import store as dev
from distribution import add_age_day_option
from github_release import store as github
from hackernews import store as hackernews


STORES = {"dev": dev, "github": github, "hackernews": hackernews}


def traffic(root):
    if not (root / "traffic.json").exists():
        return None
    data = json.loads(read_output(root, "traffic.json"))
    if (not isinstance(data, dict) or not has_text(data.get("source"))
            or type(data.get("visits")) is not int or data["visits"] < 0):
        raise ValueError("traffic.json needs an analytics source and a nonnegative integer visits count")
    try:
        start, end = (date.fromisoformat(data[key]) for key in ("from", "through"))
    except (ValueError, TypeError, KeyError) as error:
        raise ValueError("traffic.json needs ISO dates for from and through") from error
    if start > end:
        raise ValueError("traffic.json ends before its start date")
    return {key: data[key] for key in ("visits", "source", "from", "through")}


def campaign_report(root, *, age_day=None):
    root = root.resolve()
    check_campaign(root)
    manifest = json.loads(read_output(root, "manifest.json"))
    channels = {}
    for name in manifest["posts"]:
        store = STORES.get(name)
        if store:
            state = store.status(root, age_day=age_day)
            channels[name] = {key: state[key] for key in
                              ("status", "receipt", "latest", "sample", "sample_note", "age_seconds", "undated_samples")
                              if key in state}
        else:
            sample_field = "latest" if age_day is None else "sample"
            channels[name] = {"status": "manual / untracked", "receipt": None, sample_field: None}
    report = {"directory": str(root), "project": manifest["project"], "release": manifest["release"],
              "channels": channels, "traffic": traffic(root)}
    if age_day is not None:
        report["age_day"] = age_day
    return report


def display(report):
    release = report["release"]
    lines = [f"{report['project']} | {release['label'] if release else 'project campaign'}",
             report["directory"]]
    day = report.get("age_day")
    if day is not None:
        lines.append(f"  Publication age day {day} ({day * 24} to under {(day + 1) * 24} hours)")
    for name, channel in report["channels"].items():
        sample = channel["latest" if day is None else "sample"]
        metrics = channel.get("sample_note", "no recorded sample")
        if sample:
            metrics = ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in sample.items() if k != "observed_at")
            metrics += " as of " + sample["observed_at"]
            if day is not None:
                metrics += f" (age {timedelta(seconds=channel['age_seconds'])})"
        if channel.get("undated_samples"):
            metrics += f" ({channel['undated_samples']} samples without a usable timestamp)"
        lines.append(f"  {name:<12} {channel['status']:<19} {metrics}")
    observed = report["traffic"]
    traffic_label = "Traffic (export window)" if day is not None else "Traffic     "
    lines.append(f"  {traffic_label} " + (f"{observed['visits']} visits, {observed['from']} through "
                 f"{observed['through']} ({observed['source']})" if observed else "no attributed traffic supplied"))
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaigns", nargs="*", type=Path, help="Campaign directories in comparison order")
    parser.add_argument("--project", type=Path, help="Discover numbered campaign directories in this project (default: current directory)")
    parser.add_argument("--json", action="store_true", help="Include the recorded publication receipts")
    add_age_day_option(parser)
    args = parser.parse_args()
    if args.project and args.campaigns:
        parser.error("Choose explicit campaigns or a project directory")
    directories = args.campaigns
    if not directories:
        project = args.project or Path.cwd()
        if not project.is_dir():
            parser.error(f"Expected a project directory: {project}")
        numbered = []
        for path in project.iterdir():
            match = re.fullmatch(r"promote-output(?:-([1-9][0-9]*))?", path.name)
            if match and match[1] != "1" and path.is_dir() and not path.is_symlink():
                numbered.append((int(match[1] or 1), path))
        directories = [path for _, path in sorted(numbered)]
    reports, issues = [], []
    for directory in directories:
        try:
            reports.append(campaign_report(directory, age_day=args.age_day))
        except (ValueError, OSError, sqlite3.Error) as error:
            issues.append({"directory": str(directory), "error": str(error)})
    if args.json:
        print(json.dumps({"campaigns": reports, "issues": issues}, indent=2))
    else:
        print("\n\n".join(map(display, reports)) or "No valid campaigns found.")
        for issue in issues:
            print(f"{issue['directory']}: {issue['error']}", file=sys.stderr)
    return int(bool(issues))


if __name__ == "__main__":
    raise SystemExit(main())

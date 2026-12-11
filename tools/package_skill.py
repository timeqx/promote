"""Build or verify the portable skill ZIP from its distribution files."""

import argparse
from pathlib import Path
import re
import zipfile


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/promote"
ARCHIVE = ROOT / "promote-skill.zip"


def members():
    for pattern in ("LICENSE", "SKILL.md", "references/*.md", "scripts/*.py", "scripts/*.json"):
        for path in sorted(SKILL.glob(pattern)):
            # Ship identical UTF-8 text on checkouts with LF or CRLF.
            yield "promote/" + path.relative_to(SKILL).as_posix(), path.read_text(encoding="utf-8").encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--tag", help="Verify a release tag against the skill version")
    args = parser.parse_args()
    if args.tag:
        version = re.search(r'^  version: "([0-9]+\.[0-9]+\.[0-9]+)"$',
                            (SKILL / "SKILL.md").read_text(encoding="utf-8"), re.M)
        if not version or args.tag != "v" + version[1]:
            parser.exit(1, "Release tag differs from the skill version.\n")
    if args.check:
        with zipfile.ZipFile(ARCHIVE) as archive:
            expected = dict(members())
            if sorted(archive.namelist()) != sorted(expected) or any(
                    archive.read(name) != content for name, content in expected.items()):
                parser.exit(1, "Rebuild promote-skill.zip with python tools/package_skill.py\n")
    else:
        with zipfile.ZipFile(ARCHIVE, "w") as archive:
            for name, content in members():
                info = zipfile.ZipInfo(name)
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(info, content, compress_type=zipfile.ZIP_DEFLATED)


if __name__ == "__main__":
    main()

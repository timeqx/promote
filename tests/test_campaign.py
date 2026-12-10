import json
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


CHECKER = (Path(__file__).resolve().parents[1] / "skills" / "promote"
           / "scripts" / "check_campaign.py")
check_campaign = runpy.run_path(str(CHECKER))["check_campaign"]


class CampaignTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.posts = self.root / "posts"
        self.posts.mkdir()
        for filename in ("brief.md", "distribution.md", "posts/dev.md"):
            (self.root / filename).write_text("Sample draft.", encoding="utf-8")
        self.video = {"mode": "none", "outcome": "none", "reference": None,
                      "note": "Text-only campaign requested."}
        self.manifest = {"schema_version": 1, "status": "draft", "project": "Sample",
                         "release": None, "video": self.video, "posts": {"dev": "posts/dev.md"}}

    def write_manifest(self):
        (self.root / "manifest.json").write_text(json.dumps(self.manifest), encoding="utf-8")

    def test_video_mode_contract(self):
        valid = {
            "auto": {"existing", "generated", "none"},
            "existing": {"existing", "unavailable"},
            "generate": {"generated", "unavailable"},
            "none": {"none"},
        }
        for mode, outcomes in valid.items():
            for outcome in ("existing", "generated", "none", "unavailable"):
                with self.subTest(mode=mode, outcome=outcome):
                    media = "../demo.mp4" if outcome in ("existing", "generated") else None
                    self.video.update(mode=mode, outcome=outcome, reference=media)
                    self.write_manifest()
                    if outcome in outcomes:
                        self.assertEqual(check_campaign(self.root), 1)
                    else:
                        with self.assertRaisesRegex(ValueError, "Invalid video mode"):
                            check_campaign(self.root)

    def test_rejects_false_or_missing_media_reference(self):
        for mode, outcome, ref in (("none", "none", "../demo.mp4"),
                                   ("existing", "existing", None),
                                   ("generate", "generated", " ")):
            with self.subTest(mode=mode):
                self.video.update(mode=mode, outcome=outcome, reference=ref)
                self.write_manifest()
                with self.assertRaisesRegex(ValueError, "reference"):
                    check_campaign(self.root)

    def test_release_campaign_all_platforms(self):
        platforms = "reddit dev x linkedin hackernews producthunt youtube tiktok github indiehackers"
        for name in platforms.split():
            filename = f"posts/{name}.md"
            self.manifest["posts"][name] = filename
            (self.root / filename).write_text(f"Draft for {name}", encoding="utf-8")
        self.manifest["release"] = {"label": "v1", "source": "CHANGELOG.md at tag v1"}
        self.write_manifest()
        result = subprocess.run([sys.executable, str(CHECKER), str(self.root)],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("10 platforms", result.stdout)

    def test_rejects_invalid_metadata(self):
        for field, value in (("status", "published"), ("schema_version", True),
                             ("release", {"label": "v1"}), ("posts", {}),
                             ("posts", {"twitter": "posts/twitter.md"}),
                             ("posts", {"dev": "../outside.md"})):
            with self.subTest(field=field, value=value):
                before = self.manifest.copy()
                self.manifest[field] = value
                self.write_manifest()
                with self.assertRaises(ValueError):
                    check_campaign(self.root)
                self.manifest = before

    def test_rejects_missing_extra_and_empty_drafts(self):
        self.write_manifest()
        extra = self.posts / "x.md"
        extra.write_text("Unlisted draft", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "missing from manifest"):
            check_campaign(self.root)
        extra.unlink()
        draft = self.posts / "dev.md"
        draft.write_text("  \n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Empty"):
            check_campaign(self.root)
        draft.unlink()
        with self.assertRaisesRegex(ValueError, "Expected a file"):
            check_campaign(self.root)

    def test_invalid_json_exits_with_diagnostic(self):
        (self.root / "manifest.json").write_text("{", encoding="utf-8")
        result = subprocess.run([sys.executable, str(CHECKER), str(self.root)],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Invalid campaign", result.stderr)
        self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "skills/promote/scripts")]
from collect_campaign import collect
from distribution import record_existing
from report import campaign_report, github


class CampaignToolsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name).resolve()
        self.output = self.project / "promote-output"
        release = {"label": "v1", "source": "1" * 40}
        self.context = {"release": release, "defaults": {"platforms": ["reddit", "github"]}}
        manifest = {
            "schema_version": 1, "status": "draft", "project": "Trial", "release": dict(release),
            "video": {"mode": "none", "outcome": "none", "note": "Text only", "reference": None},
            "strategy": "strategy.md", "posts": {"reddit": "posts/reddit.md", "github": "posts/github.md"},
            "reddit_drafts": {
                name: {"status": "unverified", "note": "Verify community rules.", "path": f"posts/reddit/{name}.md"}
                for name in ("sideproject", "opensource")
            }
        }
        files = {"brief.md": "Shipped evidence", "strategy.md": "Audience fit",
                 "distribution.md": "Check each community", **{p: p for p in manifest["posts"].values()},
                 **{r["path"]: name for name, r in manifest["reddit_drafts"].items()}}
        self.response = {"manifest": manifest, "files": files}

    def test_rejects_escape_release_drift_and_duplicate_drafts_atomically(self):
        files = self.response["files"]
        files["../outside.md"] = "outside"
        with self.assertRaisesRegex(ValueError, "Unexpected campaign file"):
            collect(self.response, self.context, self.output)
        del files["../outside.md"]
        release = self.response["manifest"]["release"]
        release["label"] = "main"
        with self.assertRaisesRegex(ValueError, "exact tag"):
            collect(self.response, self.context, self.output)
        release["label"] = "v1"
        files["posts/reddit/opensource.md"] = " SideProject  "
        with self.assertRaisesRegex(ValueError, "own draft"):
            collect(self.response, self.context, self.output)
        self.assertEqual(list(self.project.iterdir()), [])

    def test_campaign_and_recorded_metrics_in_one_readonly_report(self):
        collect(self.response, self.context, self.output)
        with self.assertRaisesRegex(ValueError, "fresh"):
            collect(self.response, self.context, self.output)
        draft = campaign_report(self.output)
        self.assertEqual(draft["channels"]["reddit"]["status"], "manual / untracked")
        self.assertIsNone(draft["traffic"])
        self.assertFalse((self.output / github.filename).exists())
        with closing(github.open(self.output, create=True)) as db:
            record_existing(db, "approval", "maker", {}, {"id": 7})
            github.sample(db, {"reactions": 3, "asset_downloads": 0})
        traffic = {"visits": 0, "from": "2026-01-01", "through": "2026-01-04", "source": "Tagged CLI launch link"}
        (self.output / "traffic.json").write_text(json.dumps(traffic))
        # A damaged subsequent run must preserve the other campaigns in the report.
        (self.project / "promote-output-2").mkdir()
        result = subprocess.run([sys.executable, "-B", str(ROOT / "skills/promote/scripts/report.py"),
                                 "--project", str(self.project), "--json"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        data = json.loads(result.stdout)
        self.assertEqual(len(data["issues"]), 1)
        report, = data["campaigns"]
        self.assertEqual(report["traffic"], traffic)
        state = report["channels"]["github"]
        self.assertEqual((state["status"], state["latest"]["asset_downloads"]), ("published", 0))

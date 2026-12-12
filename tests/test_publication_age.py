from contextlib import closing
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / "skills/promote/scripts"
sys.path.insert(0, str(SCRIPTS))
from distribution import record_existing
from report import STORES


class PublicationAgeTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name).resolve()
        self.first = self.campaign("promote-output")
        self.second = self.campaign("promote-output-2")

    def campaign(self, name):
        root = self.project / name
        (root / "posts").mkdir(parents=True)
        posts = {channel: f"posts/{channel}.md" for channel in (*STORES, "linkedin")}
        manifest = {"schema_version": 1, "project": "Tool", "status": "draft", "release": None,
                    "video": {"mode": "none", "outcome": "none", "note": "Text only", "reference": None},
                    "posts": posts}
        (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        for filename in ("brief.md", "distribution.md", *posts.values()):
            (root / filename).write_text("Fixture draft", encoding="utf-8")
        return root

    def seed(self, root, channel, publication_id, published, samples):
        store = STORES[channel]
        with closing(store.open(root, create=True)) as db:
            receipt = {"id": publication_id, "published_at": published}
            record_existing(db, "approved", "maker", {}, receipt)
            columns = ", ".join(store.metrics)
            with db:
                db.executemany(f"INSERT INTO samples (observed_at, {columns}) VALUES (?, ?, ?)", samples)

    def cli(self, script, *args):
        return subprocess.run([sys.executable, "-B", str(SCRIPTS / script), *map(str, args)],
                              cwd=self.project, capture_output=True, text=True)

    def test_provider_comparisons_use_publication_age_and_exact_boundaries(self):
        for channel, script in (("dev", "dev.py"), ("github", "github_release.py"), ("hackernews", "hackernews.py")):
            with self.subTest(channel=channel):
                self.seed(self.first, channel, 1, "2026-01-01T20:00:00-04:00", [
                    ("2026-01-01T23:59:59.999999Z", 99, 99),
                    ("2026-01-02T00:00:00Z", 0, 0),
                    ("2026-01-04T01:59:59.999999+02:00", 5, 8),
                    ("2026-01-04T00:00:00Z", 40, 50),
                    ("2026-01-03T00:00:00Z", 2, 3),  # An older observation inserted later.
                ])
                self.seed(self.second, channel, 2, "2026-06-10T08:00:00+08:00", [
                    ("2026-06-11T00:00:00Z", 0, 12),
                    ("2026-06-13T20:00:00Z", 100, 100),
                ])
                compared = self.cli(script, "compare", self.first, self.second, "--age-day", 1)
                self.assertEqual(compared.returncode, 0, compared.stderr)
                result = json.loads(compared.stdout)
                self.assertEqual(result["first"]["age_seconds"], 172799.999999)
                self.assertEqual(result["second"]["age_seconds"], 86400)
                self.assertEqual(result["second_minus_first"], dict(zip(STORES[channel].metrics, (-5, 4))))
                day_zero = STORES[channel].status(self.first, age_day=0)["sample"]
                self.assertEqual(day_zero["observed_at"], "2026-01-02T00:00:00Z")
                gap = self.cli(script, "compare", self.first, self.second, "--age-day", 2)
                self.assertNotEqual(gap.returncode, 0)
                self.assertIn(str(self.second), gap.stderr)
                self.assertIn("No dated sample", gap.stderr)

    def test_project_report_preserves_missing_samples_zeros_and_the_traffic_window(self):
        self.seed(self.first, "dev", 1, "2026-01-01T00:00:00Z", [
            ("2026-01-01T02:00:00Z", 0, 0),
            ("2026-01-01T03:00:00", 12, 10),
            ("2026-01-02T02:00:00Z", 4, 5),
        ])
        self.seed(self.first, "github", 2, None, [("2026-01-01T20:00:00Z", 3, 4)])
        traffic = {"visits": 10, "source": "Server logs", "from": "2026-01-01", "through": "2026-01-31"}
        (self.first / "traffic.json").write_text(json.dumps(traffic), encoding="utf-8")
        result = self.cli("report.py", "--project", self.project, "--age-day", 0, "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        first, second = json.loads(result.stdout)["campaigns"]
        self.assertEqual(first["age_day"], 0)
        self.assertEqual(first["traffic"], traffic)
        self.assertEqual(first["channels"]["dev"]["sample"]["reactions"], 0)
        self.assertEqual(first["channels"]["dev"]["undated_samples"], 1)
        self.assertIn("no publication time", first["channels"]["github"]["sample_note"])
        self.assertEqual(first["channels"]["linkedin"]["status"], "manual / untracked")
        self.assertIsNone(second["channels"]["dev"]["sample"])
        self.assertFalse((self.second / STORES["dev"].filename).exists())
        text = self.cli("report.py", self.first, "--age-day", 0)
        self.assertEqual(text.returncode, 0, text.stderr)
        self.assertIn("age 2:00:00", text.stdout)
        self.assertIn("Traffic (export window)", text.stdout)
        self.assertIn("2026-01-01 through 2026-01-31", text.stdout)
        default = self.cli("report.py", self.first, "--json")
        self.assertEqual(default.returncode, 0, default.stderr)
        dev = json.loads(default.stdout)["campaigns"][0]["channels"]["dev"]
        self.assertEqual(dev["latest"]["reactions"], 4)
        self.assertNotIn("sample", dev)

    def test_invalid_day_is_rejected_even_for_an_empty_project(self):
        empty = self.project / "empty"
        empty.mkdir()
        result = self.cli("report.py", "--project", empty, "--age-day", -1)
        self.assertEqual(result.returncode, 2)
        self.assertIn("zero or greater", result.stderr)

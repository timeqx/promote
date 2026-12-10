import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


SOURCE = Path(__file__).resolve().parents[1]


class CliTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        build = subprocess.run(
            ["cargo", "build", "--locked", "--message-format=json"],
            cwd=SOURCE, stdout=subprocess.PIPE, text=True, check=True,
        )
        artifacts = (json.loads(line) for line in build.stdout.splitlines())
        cls.binary = next(a["executable"] for a in artifacts if a.get("executable"))

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="promote-cli-")
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name)

    def run_cli(self, *args):
        return subprocess.run([self.binary, *args], cwd=self.project,
                              capture_output=True, text=True)

    def report(self, *args):
        result = self.run_cli(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_project_defaults(self):
        self.assertEqual(self.report("config"), {"video_mode": "auto", "platforms": []})
        settings = self.project / ".promote.json"
        settings.write_text('{"platforms":["dev","github"],"video_mode":"none"}', encoding="utf-8-sig")
        self.assertEqual(self.report("config")["platforms"], ["dev", "github"])
        for invalid in ([], {"platforms": ["dev", "dev"]}, {"platforms": ["unknown"]},
                        {"video_mode": "new"}, {"typo": "auto"}):
            with self.subTest(invalid=invalid):
                settings.write_text(json.dumps(invalid), encoding="utf-8")
                result = self.run_cli("config")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(".promote.json", result.stderr)

    def test_resolves_actual_tags_without_changing_checkout(self):
        def git(*args):
            return subprocess.run(["git", *args], cwd=self.project, check=True,
                                  capture_output=True, text=True).stdout.strip()

        git("init")
        git("config", "user.email", "tester@example.invalid")
        git("config", "user.name", "Tester")
        git("commit", "--allow-empty", "-m", "Initial version")
        first = git("rev-parse", "HEAD")
        git("tag", "-a", "v1", "-m", "Release 1")
        git("commit", "--allow-empty", "-m", "Second version")
        second = git("rev-parse", "HEAD")
        git("tag", "v2")
        git("commit", "--allow-empty", "-m", "Unreleased work")
        head = git("rev-parse", "HEAD")
        self.assertEqual(self.report("release", "v1")["release"], {"label": "v1", "source": first})
        self.assertEqual(self.report("release")["release"], {"label": "v2", "source": second})
        git("branch", "refs/tags/branch-only")
        for label in ("HEAD", "v1~1", "missing", "branch-only"):
            self.assertNotEqual(self.run_cli("release", label).returncode, 0)
        self.assertEqual(head, git("rev-parse", "HEAD"))

    def test_history_keeps_later_runs_when_one_is_incomplete(self):
        sample = {"schema_version": 1, "project": "Fixture", "status": "draft",
                  "release": None, "posts": {"dev": "posts/dev.md"}}
        for name in ("promote-output", "promote-output-2", "promote-output-10", "unrelated"):
            folder = self.project / name
            folder.mkdir()
            if name != "promote-output":
                (folder / "manifest.json").write_text(json.dumps(sample), encoding="utf-8")
        result = self.report("history")
        self.assertEqual([c["directory"] for c in result["campaigns"]],
                         ["promote-output-2", "promote-output-10"])
        self.assertEqual(result["issues"][0]["directory"], "promote-output")
        self.assertIn("manifest.json", result["issues"][0]["error"])

    def test_missing_media(self):
        result = self.run_cli("media", "missing.mp4")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("local media file", result.stderr)

    @unittest.skipUnless(shutil.which("ffprobe"), "requires ffprobe on PATH")
    def test_media_uses_real_video_stream(self):
        clip = self.project / "a clip.y4m"
        clip.write_bytes(b"YUV4MPEG2 W2 H2 F1:1 Ip A1:1 C420jpeg\nFRAME\n" + bytes(6))
        report = self.report("media", clip.name)
        self.assertEqual(report["video_stream"]["width"], 2)
        self.assertEqual(report["video_stream"]["height"], 2)
        clip.write_text("This is not a video.", encoding="utf-8")
        self.assertNotEqual(self.run_cli("media", clip.name).returncode, 0)

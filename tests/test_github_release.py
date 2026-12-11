import io
import json
from datetime import datetime, timezone
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch


SCRIPTS = Path(__file__).resolve().parents[1] / "skills/promote/scripts"
sys.path.insert(0, str(SCRIPTS))
import github_release as gh


COMMIT = "a" * 40
TAG_OBJ = "b" * 40
BASE = "/repos/org/tool"
TAG_PATH = BASE + "/releases/tags/series%2Fv1"
REF_PATH = BASE + "/git/ref/tags/series/v1"


class GitHubReleaseTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.manifest = {"schema_version": 1, "status": "draft", "project": "Tool",
                         "release": {"label": "series/v1", "source": "Local tag at commit " + COMMIT},
                         "posts": {"github": "posts/github.md"},
                         "video": {"mode": "none", "outcome": "none", "reference": None, "note": "Text"},
                         "github_review": {"status": "eligible", "repository": "Org/Tool", "note": "Maintainer release.",
                                           "source": "https://github.com/org/tool/blob/main/RELEASING.md",
                                           "checked_on": datetime.now(timezone.utc).date().isoformat()}}
        self.campaign = self.make_campaign("A")
        self.remote = {"id": 27, "url": "https://api.github.com/repos/Org/Tool/releases/27",
                       "author": {"login": "Maker"}, "published_at": "2026-12-11T00:00:00Z", "draft": False,
                       "tag_name": "series/v1", "name": "Tool release", "body": "The changes.\r\n", "prerelease": False}
        self.exists = False
        self.calls = []
        key = patch.dict(os.environ, GITHUB_TOKEN="offline-test-token")
        key.start()
        self.addCleanup(key.stop)

    def make_campaign(self, name):
        root = self.root / name
        (root / "posts").mkdir(parents=True)
        (root / "manifest.json").write_text(json.dumps(self.manifest))
        (root / "brief.md").write_text("Release evidence.")
        (root / "distribution.md").write_text("Repository release instructions.")
        (root / "posts/github.md").write_text("# Release title\n\nTool release\n\n# Announcement body\n\nThe changes.\n")
        return root

    def request(self, path, *, token=None, payload=None):
        self.calls.append((path, payload))
        if path == "/user":
            return {"login": "maker"}
        if path == REF_PATH:
            return {"ref": "refs/tags/series/v1", "object": {"type": "tag", "sha": TAG_OBJ}}
        if path == BASE + "/git/tags/" + TAG_OBJ:
            return {"object": {"type": "commit", "sha": COMMIT}}
        if path == TAG_PATH:
            if self.exists:
                return self.remote
            raise gh.ApiError(404)
        if path == BASE + "/releases" and payload:
            self.exists = True
            return self.remote
        if path == BASE + "/releases/" + str(self.remote["id"]):
            return self.remote
        if path.endswith("/assets?per_page=100&page=1"):
            return [{"id": i + 1, "download_count": 2} for i in range(100)]
        if path.endswith("/assets?per_page=100&page=2"):
            return [{"id": 101, "download_count": 4}]
        if path.endswith("/reactions?per_page=100&page=1"):
            return [{"id": 18}]
        self.fail(f"Unexpected request: {path}")

    def plan(self, campaign=None):
        return gh.preview(campaign or self.campaign, "ORG/Tool", "@Maker")

    def publish(self, request=None):
        return gh.publish(self.campaign, "Org/Tool", "maker", self.plan()["approval"], request=request or self.request)

    def test_offline_preview_and_approval_binding(self):
        cmd = [sys.executable, "-B", SCRIPTS / "github_release.py", "preview", self.campaign,
               "--repo", "Org/Tool", "--account", "Maker"]
        plan = json.loads(subprocess.check_output(cmd))
        self.assertEqual(plan["payload"]["target_commitish"], COMMIT)
        self.assertFalse((self.campaign / gh.store.filename).exists())
        for account, prerelease in (("another", False), ("maker", True)):
            with self.assertRaisesRegex(ValueError, "Approval differs"):
                gh.publish(self.campaign, "org/tool", account, plan["approval"], prerelease, self.request)
        with self.assertRaisesRegex(ValueError, "reviewed GitHub repository"):
            gh.preview(self.campaign, "elsewhere/tool", "maker")
        for status in ("excluded", "unverified", "conditional"):
            self.manifest["github_review"]["status"] = status
            (self.campaign / "manifest.json").write_text(json.dumps(self.manifest))
            with self.assertRaisesRegex(ValueError, "eligible review"):
                self.publish()
        self.assertFalse(self.calls)

    def test_publish_checks_identity_tag_and_replays_receipt(self):
        with self.assertRaisesRegex(ValueError, "different account"):
            self.publish(request=Mock(return_value={"login": "someone-else"}))
        receipt = self.publish()
        self.assertEqual(receipt["commit"], COMMIT)
        self.assertEqual(receipt["id"], 27)
        calls = list(self.calls)
        self.assertEqual(self.publish(), receipt)
        self.assertEqual(self.calls, calls)
        posted = [payload for _, payload in calls if payload]
        self.assertEqual(posted, [self.plan()["payload"]])
        self.assertEqual(posted[0]["make_latest"], "false")

    def test_tag_drift_missing_or_wrong_reference_prevents_post(self):
        for remote in ({"ref": "refs/heads/series/v1", "object": {"type": "commit", "sha": COMMIT}},
                       {"ref": "refs/tags/series/v1", "object": {"type": "commit", "sha": "f"*40}}, None):
            def request(path, **kwargs):
                if path == REF_PATH:
                    if remote is None:
                        raise gh.ApiError(404)
                    return remote
                return self.request(path, **kwargs)
            with self.assertRaises(ValueError):
                self.publish(request)
            self.assertEqual(gh.store.status(self.campaign)["status"], "draft")
        self.assertFalse(any(payload for _, payload in self.calls))

    def test_expired_review_stops_before_remote_lookup(self):
        self.manifest["github_review"]["checked_on"] = "2000-01-01"
        (self.campaign / "manifest.json").write_text(json.dumps(self.manifest))
        with self.assertRaisesRegex(ValueError, "30 days"):
            self.publish()
        self.assertFalse(self.calls)

    def test_existing_release_can_only_be_tracked_with_matching_notes(self):
        self.exists = True
        with self.assertRaisesRegex(ValueError, "already has a release"):
            self.publish()
        self.remote["body"] = "Different release notes"
        with self.assertRaisesRegex(ValueError, "differs"):
            gh.attach(self.campaign, self.plan(), self.request)
        self.remote["body"] = "The changes."
        self.assertEqual(gh.attach(self.campaign, self.plan(), self.request)["id"], 27)
        self.assertFalse(any(payload for _, payload in self.calls))

    def test_lost_response_and_recovery_using_saved_preview(self):
        def uncertain(path, **kwargs):
            result = self.request(path, **kwargs)
            if kwargs.get("payload"):
                raise TimeoutError("Lost response")
            return result
        with self.assertRaisesRegex(ValueError, "uncertain"):
            self.publish(uncertain)
        with self.assertRaisesRegex(ValueError, "already has"):
            self.publish()
        self.remote["author"] = {"login": "unrelated"}
        with self.assertRaisesRegex(ValueError, "differs"):
            gh.attach(self.campaign, request=self.request)
        self.remote["author"] = {"login": "Maker"}
        (self.campaign / "posts/github.md").write_text("Later edits")
        self.assertEqual(gh.attach(self.campaign, request=self.request)["id"], 27)
        self.assertEqual(sum(payload is not None for _, payload in self.calls), 1)

    def test_rejection_and_inconclusive_confirmation_preserve_correct_state(self):
        def rejected(path, **kwargs):
            if kwargs.get("payload"):
                raise gh.ApiError(422)
            return self.request(path, **kwargs)
        with self.assertRaisesRegex(gh.ApiError, "422"):
            self.publish(rejected)
        self.assertEqual(gh.store.status(self.campaign)["status"], "draft")
        def changed(path, **kwargs):
            if path == REF_PATH and self.exists:
                raise gh.ApiError(404)
            return self.request(path, **kwargs)
        with self.assertRaisesRegex(ValueError, "could not be confirmed"):
            self.publish(changed)
        self.assertEqual(gh.store.status(self.campaign)["status"], "pending")

    def test_paged_metrics_no_partial_samples_and_offline_comparison(self):
        self.publish()
        left = gh.measure(self.campaign, self.request)
        self.assertEqual((left["asset_downloads"], left["reactions"]), (204, 1))
        def incomplete(path, **kwargs):
            if path.endswith("/assets?per_page=100&page=2"):
                return [{"id": 1, "download_count": 20}]
            return self.request(path, **kwargs)
        with self.assertRaisesRegex(ValueError, "repeated item"):
            gh.measure(self.campaign, incomplete)
        self.assertEqual(gh.store.status(self.campaign)["latest"], left)
        second = self.make_campaign("B")
        self.remote.update(id=29, url="https://api.github.com/repos/org/tool/releases/29",
                           reactions={"total_count": 6})
        gh.attach(second, self.plan(second), self.request)
        gh.measure(second, self.request)
        delta = gh.store.compare(self.campaign, second)["second_minus_first"]
        self.assertEqual(delta, {"reactions": 5, "asset_downloads": 0})

    @patch("github_release.http.client.HTTPSConnection")
    def test_http_transport_pins_host_without_redirect_or_retry(self, connection):
        response = io.BytesIO(b'{"id":1}')
        response.status = 201
        conn = connection.return_value
        conn.getresponse.return_value = response
        gh.api(BASE + "/releases", token="fake", payload=self.plan()["payload"])
        connection.assert_called_once_with("api.github.com", timeout=30)
        method, path, body, headers = conn.request.call_args.args
        self.assertEqual((method, path), ("POST", BASE + "/releases"))
        self.assertEqual(json.loads(body), self.plan()["payload"])
        self.assertEqual(headers["Authorization"], "Bearer fake")
        conn.getresponse.return_value = Mock(status=307)
        with self.assertRaisesRegex(gh.ApiError, "307"):
            gh.api("/user", token="fake")
        self.assertEqual(conn.request.call_count, 2)

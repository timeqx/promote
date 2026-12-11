from concurrent.futures import ThreadPoolExecutor
import io
import json
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from threading import Event
import unittest
from unittest.mock import Mock, patch


SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "promote" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import dev


class DevDistributionTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.campaign = self.make_campaign("first")
        self.remote = {"id": 27, "url": "https://dev.to/maker/sorting-notes",
                       "published_at": "2026-12-10T04:30:00Z", "user": {"username": "maker"},
                       "title": "Sorting notes", "body_markdown": "A worked example. AI assisted.",
                       "comments_count": 3, "public_reactions_count": 8}
        self.calls = []
        keys = patch.dict(os.environ, DEV_API_KEY="dummy-local-test-key")
        keys.start()
        self.addCleanup(keys.stop)

    def make_campaign(self, name):
        root = self.root / name
        (root / "posts").mkdir(parents=True)
        (root / "brief.md").write_text("Technical tutorial.")
        (root / "distribution.md").write_text("Eligible after editorial review.")
        manifest = {"schema_version": 1, "project": name, "status": "draft", "release": None,
                    "video": {"mode": "none", "outcome": "none", "reference": None, "note": "Text only"},
                    "posts": {"dev": "posts/dev.md"},
                    "dev_review": {"status": "eligible", "source": "https://dev.to/guidelines-for-ai-assisted-articles-on-dev/",
                                   "checked_on": datetime.now(timezone.utc).date().isoformat(), "note": "Technical tutorial with author disclosure."}}
        (root / "manifest.json").write_text(json.dumps(manifest))
        (root / "posts/dev.md").write_text("# Title\n\nSorting notes\n\n# Description\n\nTutorial\n\n"
                                         "# Tags\n\npython, tutorial\n\n# Article\n\nA worked example. AI assisted.\n")
        return root

    def request(self, path, **kwargs):
        self.calls.append((path, kwargs))
        return {"username": "maker"} if path == "users/me" else dict(self.remote)

    def publish(self, root=None, request=None):
        root = root or self.campaign
        approval = dev.preview(root, "maker")["approval"]
        return dev.publish(root, "maker", approval, request or self.request)

    def test_preview_cli_and_stale_or_redirected_approval(self):
        result = subprocess.run([sys.executable, "-B", str(SCRIPTS / "dev.py"), "preview",
                                 str(self.campaign), "--account", "@Maker"], capture_output=True, check=True)
        preview = json.loads(result.stdout)
        self.assertEqual(preview["article"]["body_markdown"], self.remote["body_markdown"])
        self.assertFalse((self.campaign / dev.DB_NAME).exists())
        with self.assertRaisesRegex(ValueError, "Approval differs"):
            dev.publish(self.campaign, "other", preview["approval"], self.request)
        with (self.campaign / "posts/dev.md").open("a") as f:
            f.write("An edit.")
        with self.assertRaisesRegex(ValueError, "Approval differs"):
            dev.publish(self.campaign, "maker", preview["approval"], self.request)
        self.assertEqual(self.calls, [])

    def test_rules_review_and_identity_before_post(self):
        with self.assertRaisesRegex(ValueError, "different account"):
            self.publish(request=lambda *a, **kw: {"username": "other"})
        file = self.campaign / "manifest.json"
        manifest = json.loads(file.read_text())
        for status in ("conditional", "excluded", "unverified", None):
            with self.subTest(status=status):
                if status:
                    manifest["dev_review"]["status"] = status
                else:
                    del manifest["dev_review"]
                file.write_text(json.dumps(manifest))
                with self.assertRaisesRegex(ValueError, "rules review"):
                    self.publish()
        self.assertEqual(self.calls, [])

    def test_review_age_at_publication_and_receipt_replay(self):
        file = self.campaign / "manifest.json"
        manifest = json.loads(file.read_text())
        today = datetime.now(timezone.utc).date()
        for age in (31, -1, 30):
            manifest["dev_review"]["checked_on"] = (today - timedelta(days=age)).isoformat()
            file.write_text(json.dumps(manifest))
            if age == 30:
                receipt = self.publish()
            else:
                with self.assertRaisesRegex(ValueError, "30 days"):
                    self.publish()
                self.assertFalse(self.calls)
        with patch("dev.require_recent_review", side_effect=AssertionError("rechecked a receipt")):
            self.assertEqual(self.publish(), receipt)

    def test_incomplete_review_or_front_matter_cannot_be_approved(self):
        file = self.campaign / "manifest.json"
        manifest = json.loads(file.read_text())
        review = manifest["dev_review"].copy()
        for key, value in (("source", "https://example.org/"), ("checked_on", "unknown")):
            with self.subTest(field=key):
                manifest["dev_review"] = {**review, key: value}
                file.write_text(json.dumps(manifest))
                with self.assertRaisesRegex(ValueError, "dev_review"):
                    dev.preview(self.campaign, "maker")
        manifest["dev_review"] = review
        file.write_text(json.dumps(manifest))
        post = self.campaign / "posts/dev.md"
        post.write_text(post.read_text().replace("A worked example.", "---\npublished: false\n---\nA worked example."))
        with self.assertRaisesRegex(ValueError, "front matter"):
            dev.preview(self.campaign, "maker")
        self.assertFalse((self.campaign / dev.DB_NAME).exists())

    def test_retry_returns_receipt_and_compare_uses_recorded_samples(self):
        receipt = self.publish()
        self.assertEqual(self.publish(), receipt)
        self.assertEqual([path for path, _ in self.calls], ["users/me", "articles"])
        self.assertEqual(self.calls[1][1]["article"]["body_markdown"], self.remote["body_markdown"])
        dev.measure(self.campaign, self.request)
        self.assertEqual(self.calls[-1], ("articles/27", {}))
        second = self.make_campaign("second")
        self.remote.update(id=28, url="https://dev.to/maker/another", comments_count=1, public_reactions_count=12)
        self.publish(second)
        with self.assertRaisesRegex(ValueError, "both campaigns"):
            dev.compare(self.campaign, second)
        dev.measure(second, self.request)
        report = dev.compare(self.campaign, second)
        self.assertEqual(report["second_minus_first"], {"comments": -2, "reactions": 4})
        self.assertTrue(report["first"]["latest"]["observed_at"])
        self.remote.pop("comments_count")
        with self.assertRaisesRegex(ValueError, "counts"):
            dev.measure(second, self.request)
        self.assertEqual(dev.status(second)["latest"]["comments"], 1)

    def test_v02_receipt_and_samples_survive_upgrade(self):
        plan = dev.preview(self.campaign, "maker")
        receipt = {"id": 27, "url": self.remote["url"], "account": "maker",
                   "published_at": self.remote["published_at"]}
        db = sqlite3.connect(self.campaign / "dev-distribution.sqlite3")
        try:
            db.executescript("""
                CREATE TABLE publication (slot INTEGER PRIMARY KEY CHECK (slot = 1), approval TEXT NOT NULL,
                    account TEXT NOT NULL, article TEXT NOT NULL, attempt TEXT NOT NULL, receipt TEXT);
                CREATE TABLE samples (id INTEGER PRIMARY KEY, observed_at TEXT NOT NULL,
                    reactions INTEGER NOT NULL, comments INTEGER NOT NULL);
            """)
            db.execute("INSERT INTO publication VALUES (1, ?, ?, ?, ?, ?)",
                       (plan["approval"], "maker", json.dumps(plan["article"]), "original", json.dumps(receipt)))
            db.execute("INSERT INTO samples VALUES (1, ?, 5, 2)", (self.remote["published_at"],))
            db.commit()
        finally:
            db.close()
        self.assertEqual(dev.status(self.campaign)["latest"]["reactions"], 5)
        self.assertEqual(self.publish(), receipt)
        self.assertFalse(self.calls)
        self.assertEqual(dev.measure(self.campaign, self.request)["comments"], 3)

    def uncertain_request(self, path, **kwargs):
        if path == "articles":
            raise TimeoutError("response lost")
        return self.request(path, **kwargs)

    def test_lost_response_reconciles_read_only(self):
        with self.assertRaisesRegex(ValueError, "uncertain"):
            self.publish(request=self.uncertain_request)
        pending = dev.status(self.campaign)
        self.assertEqual(pending["status"], "pending")
        with self.assertRaisesRegex(ValueError, "already has"):
            self.publish()
        with self.assertRaisesRegex(ValueError, "expected published article"):
            dev.reconcile(self.campaign, 30, self.request)
        with self.assertRaisesRegex(ValueError, "approved title and body"):
            dev.reconcile(self.campaign, 27, lambda p: dict(self.remote, body_markdown="Different"))
        self.assertEqual(dev.reconcile(self.campaign, 27, self.request)["id"], 27)
        with self.assertRaisesRegex(ValueError, "No matching pending"):
            dev.confirm_absent(self.campaign, pending["attempt"])
        self.assertEqual(dev.status(self.campaign)["status"], "published")

    def test_confirmed_absence_and_definitive_rejection_allow_new_attempt(self):
        with self.assertRaisesRegex(ValueError, "uncertain"):
            self.publish(request=self.uncertain_request)
        attempt = dev.status(self.campaign)["attempt"]
        with self.assertRaisesRegex(ValueError, "No matching pending"):
            dev.confirm_absent(self.campaign, "someone-elses-attempt")
        dev.confirm_absent(self.campaign, attempt)
        with self.assertRaisesRegex(dev.ApiError, "422"):
            self.publish(request=Mock(side_effect=[{"username": "maker"}, dev.ApiError(422)]))
        self.assertEqual(dev.status(self.campaign)["status"], "draft")
        self.assertEqual(self.publish()["id"], 27)

    def test_active_post_survives_concurrent_recovery(self):
        started, finish = Event(), Event()

        def delayed(path, **kwargs):
            if path == "articles":
                started.set()
                self.assertTrue(finish.wait(5))
            return self.request(path, **kwargs)

        with ThreadPoolExecutor(max_workers=3) as threads:
            send = threads.submit(self.publish, request=delayed)
            self.assertTrue(started.wait(5))
            attempt = dev.status(self.campaign)["attempt"]
            clear = threads.submit(dev.confirm_absent, self.campaign, attempt)
            duplicate = threads.submit(self.publish)
            finish.set()
            self.assertEqual(send.result()["id"], 27)
            with self.assertRaisesRegex(ValueError, "No matching pending"):
                clear.result()
            try:
                self.assertEqual(duplicate.result()["id"], 27)
            except ValueError as error:
                self.assertIn("already has", str(error))
        self.assertEqual(sum(p == "articles" for p, _ in self.calls), 1)

    @patch("dev.http.client.HTTPSConnection")
    def test_http_adapter_uses_fixed_origin_and_never_follows_redirects(self, connection):
        conn = connection.return_value
        response = io.BytesIO(json.dumps(self.remote).encode())
        response.status = 201
        conn.getresponse.return_value = response
        article = dev.preview(self.campaign, "maker")["article"]
        self.assertEqual(dev.api("articles", key="test", article=article)["id"], 27)
        connection.assert_called_once_with("dev.to", timeout=30)
        method, path, body, headers = conn.request.call_args.args
        self.assertEqual((method, path, headers["api-key"]), ("POST", "/api/articles", "test"))
        self.assertEqual(json.loads(body), {"article": article})
        conn.getresponse.return_value = Mock(status=307)
        with self.assertRaisesRegex(dev.ApiError, "307"):
            dev.api("users/me", key="test")
        self.assertEqual(conn.request.call_count, 2)

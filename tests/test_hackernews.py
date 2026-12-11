from concurrent.futures import ThreadPoolExecutor
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Barrier
import unittest
from unittest.mock import Mock, patch


SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "promote" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import hackernews as hn


class HackerNewsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.first = self.campaign("first")
        self.source = "https://maker.example/tool?q=1#try"
        self.link = {"id": 17, "type": "story", "by": "Maker", "url": self.source,
                     "title": "Show HN: A &amp; B", "time": 1740000000, "score": 10,
                     "kids": [23, 24], "descendants": 8}
        self.fetch = Mock(side_effect=lambda _: dict(self.link))

    def campaign(self, name):
        root = self.base / name
        (root / "posts").mkdir(parents=True)
        for filename in ("brief.md", "distribution.md", "posts/hackernews.md"):
            (root / filename).write_text("Private project notes.")
        manifest = {"schema_version": 1, "status": "draft", "project": "Fixture", "release": None,
                    "video": {"mode": "none", "outcome": "none", "reference": None, "note": "No media."},
                    "posts": {"hackernews": "posts/hackernews.md"}}
        (root / "manifest.json").write_text(json.dumps(manifest))
        return root

    def track(self):
        return hn.track(self.first, 17, "Maker", url=self.source, fetch=self.fetch)

    def test_handoff_uses_the_review_without_writing_or_prefilling(self):
        path = self.first / "manifest.json"
        manifest = json.loads(path.read_text())
        self.assertIsNone(hn.handoff(self.first)["manual_form"])
        for state in ("eligible", "conditional", "excluded", "unverified"):
            with self.subTest(state=state):
                manifest["hackernews_review"] = {"status": state, "note": "Checked project fit.",
                    "source": "https://news.ycombinator.com/showhn.html", "checked_on": "2026-12-11"}
                path.write_text(json.dumps(manifest))
                result = json.loads(subprocess.check_output([sys.executable, "-B", SCRIPTS / "hackernews.py",
                                                             "handoff", self.first]))
                self.assertEqual(result["manual_form"], "https://news.ycombinator.com/submit" if state == "eligible" else None)
                self.assertEqual(result["private_reference"], "posts/hackernews.md")
        manifest["hackernews_review"].update(status="eligible", source="https://example.org/showhn.html")
        path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, "official HN"):
            hn.handoff(self.first)
        self.assertFalse((self.first / hn.store.filename).exists())

    def test_link_tracking_normalizes_only_origin_and_is_idempotent(self):
        receipt = hn.track(self.first, "https://news.ycombinator.com/item?id=17", "Maker",
                           url="https://MAKER.example:443/tool?q=1#try", fetch=self.fetch)
        self.assertEqual(receipt["title"], "Show HN: A & B")
        self.assertEqual(self.track(), receipt)
        self.fetch.assert_called_once_with(17)
        with self.assertRaisesRegex(ValueError, "already has"):
            hn.track(self.first, 99, "Maker", url=self.source, fetch=self.fetch)
        self.assertEqual(hn.store.status(self.first)["receipt"], receipt)

    def test_identity_errors_leave_no_receipt(self):
        for changes in ({"type": "job"}, {"type": "comment"}, {"by": "maker"}, {"id": 18}, {"dead": True},
                        {"deleted": True}, {"url": self.source.upper()}, {"url": "https://maker.example/tool?q=2#try"},
                        {"time": -1}, {"url": "https://user:pass@maker.example/tool?q=1#try"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                hn.track(self.first, 17, "Maker", url=self.source, fetch=lambda _: {**self.link, **changes})
        with self.assertRaises(ValueError):
            hn.track(self.first, 17, "Maker", url=self.source, fetch=lambda _: None)
        self.assertFalse((self.first / hn.store.filename).exists())

    def test_foreign_item_urls_and_invalid_arguments_make_no_requests(self):
        for item in ("https://evil.example/item?id=17", "https://news.ycombinator.com/item?id=17&id=21",
                     "0", "-2", "../17", True):
            with self.subTest(item=item), self.assertRaises(ValueError):
                hn.track(self.first, item, "Maker", url=self.source, fetch=self.fetch)
        for url in ("file:///tmp", "https://a:b@example.org/story", "https://maker.example/\nfoo"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                hn.track(self.first, 17, "Maker", url=url, fetch=self.fetch)
        with self.assertRaises(ValueError):
            hn.track(self.first, 17, "Maker", url=self.source, text_title="Ambiguous", fetch=self.fetch)
        self.fetch.assert_not_called()

    def test_text_story_requires_a_matching_visible_title_and_body(self):
        title = "A & B"
        self.link["title"] = "A &amp; B"
        with self.assertRaisesRegex(ValueError, "text story"):
            hn.track(self.first, 17, "Maker", text_title=title, fetch=self.fetch)
        del self.link["url"]
        with self.assertRaisesRegex(ValueError, "text story"):
            hn.track(self.first, 17, "Maker", text_title=title, fetch=self.fetch)
        self.link["text"] = "My account of building this project."
        with self.assertRaisesRegex(ValueError, "text story"):
            hn.track(self.first, 17, "Maker", text_title="Other", fetch=self.fetch)
        receipt = hn.track(self.first, 17, "Maker", text_title=title, fetch=self.fetch)
        self.assertEqual(receipt["text_title"], title)

    def test_metrics_revalidate_identity_and_preserve_last_complete_sample(self):
        self.track()
        initial = hn.measure(self.first, self.fetch)
        self.assertEqual((initial["score"], initial["comments"]), (10, 8))
        for changes in ({"descendants": None}, {"score": True}, {"dead": True}, {"by": "Another"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                hn.measure(self.first, lambda _: {**self.link, **changes})
        self.assertEqual(hn.store.status(self.first)["latest"], initial)
        second = self.campaign("second")
        self.link.update(id=19, descendants=0, score=12)
        hn.track(second, 19, "Maker", url=self.source, fetch=self.fetch)
        hn.measure(second, self.fetch)
        self.assertEqual(hn.store.compare(self.first, second)["second_minus_first"], {"score": 2, "comments": -8})

    def test_concurrent_registration_keeps_one_complete_receipt(self):
        gate = Barrier(2)
        def fetch(number):
            gate.wait(5)
            return {**self.link, "id": number}
        def run(number):
            try:
                return hn.track(self.first, number, "Maker", url=self.source, fetch=fetch)["id"]
            except ValueError as error:
                self.assertIn("already has", str(error))
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(run, [17, 18]))
        self.assertEqual(results.count(None), 1)
        status = hn.store.status(self.first)
        self.assertEqual(status["status"], "published")
        self.assertIn(status["receipt"]["id"], results)

    @patch("hackernews.http.client.HTTPSConnection")
    def test_api_uses_anonymous_get_and_rejects_redirects(self, connect):
        response = io.BytesIO(json.dumps(self.link).encode())
        response.status = 200
        conn = connect.return_value
        conn.getresponse.return_value = response
        self.assertEqual(hn.fetch_item(17)["id"], 17)
        connect.assert_called_once_with("hacker-news.firebaseio.com", timeout=30)
        conn.request.assert_called_once_with("GET", "/v0/item/17.json", headers={"User-Agent": "Promote"})
        conn.getresponse.return_value = Mock(status=302)
        with self.assertRaisesRegex(ValueError, "302"):
            hn.fetch_item(17)
        self.assertEqual(conn.request.call_count, 2)

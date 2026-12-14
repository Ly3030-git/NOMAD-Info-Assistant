"""Offline regression tests. No requests to real feeds or writes to user spaces."""
import json
import os
import tempfile
import unittest
from unittest.mock import patch

import core


class NomadTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(core.set_space, "")
        for attr, path in (("DATA", tmp.name), ("SPACES", os.path.join(tmp.name, "spaces"))):
            target = patch.object(core, attr, path)
            target.start()
            self.addCleanup(target.stop)
        core.set_space("reader")

    @staticmethod
    def note(title="AI", text="阅读笔记"):
        return core.add_note(title, text)["item"]["id"]

    def test_preferences_with_both_stored_formats(self):
        article = dict(title="Robots", summary="AI", always_recommend=True)
        for words in ["ai，视觉", ["ai", "视觉"]]:
            p = core.save_persona(dict(care=words, strict=True, ignore=["广告"]))
            self.assertEqual(core.get_persona()["care"], ["ai", "视觉"])
            self.assertTrue(core.classify(article, p)["recommended"])
            self.assertFalse(core.classify(dict(article, summary="广告"), p)["recommended"])
            self.assertTrue(core.classify(dict(article, summary="广告"), dict(p, strict=False))["recommended"])

    def test_edit_preserves_full_text_and_metadata(self):
        item = self.note()
        text = "手记" * 500
        core.update_note(item, "草图", text, "设计", "2025-03-04")
        core.update_note(item, "新标题", text)
        row = core.get_item(item)
        self.assertEqual((row["source_name"], row["date"], row["content"]), ("设计", "2025-03-04", text))
        self.assertFalse(core.update_note(item, "", "")["ok"])
        data = json.loads(core.export_items("json", "manual", True)["text"])
        self.assertEqual(data["items"][0]["content"], text)
        self.assertIn("新标题", core.export_items("md")["text"])

    def test_search_scopes_and_same_length_edits(self):
        item = self.note("testing", "alpha")
        self.note("testing", "bravo")
        self.assertEqual(core.semantic_search("alpha")["count"], 1)
        core.update_item_field(item, {"starred": True, "saved": True})
        for method in (core.search_items, core.semantic_search):
            for view in ("starred", "saved"):
                found = method("testing", view)["items"]
                self.assertEqual([d["id"] for d in found], [item])
            self.assertEqual(method("testing", source_id="nature")["count"], 0)
        core.update_note(item, "testing", "gamma")
        self.assertEqual(core.semantic_search("alpha")["count"], 0)
        self.assertEqual(core.semantic_search("gamma")["count"], 1)

    def test_paging(self):
        for i in range(35):
            self.note("travel %s" % i)
        for fn in (lambda n:core.query_items("manual", 30, "manual", n),
                   lambda n:core.search_items("travel", "manual", 30, "manual", n)["items"],
                   lambda n:core.semantic_search("travel", "manual", 30, "manual", n)["items"]):
            page1, page2 = fn(0), fn(30)
            self.assertEqual((len(page1), len(page2)), (30, 5))
            self.assertEqual(len({d["id"] for d in page1+page2}), 35)

    def test_rss_date(self):
        rss = ("<rss><channel><item><title>Science</title><link>https://example.org</link>"
               "<pubDate>Mon, 14 Dec 2026 08:30:00 +0800</pubDate></item></channel></rss>")
        items, _ = core.parse_feed(rss, "https://example.org", core.DEFAULT_SOURCES[0])
        self.assertEqual(items[0]["date"], "2026-12-14")

    def test_spaces(self):
        core.set_space("owner")
        self.note("private")
        core.set_tavily_key("demo")
        core.save_items([dict(id="example", title="public", source_id="nature", starred=True,
                              user_note="private", content="private", saved=True, zh="private")])
        core.set_space("other")
        self.assertFalse(core.get_tavily_key())
        items = core.query_items("all")
        self.assertEqual(len(items), 1)
        self.assertNotIn("private", str(core.get_item("example")))
        self.assertFalse(items[0]["saved"] or items[0]["starred"])
        core.set_tavily_key("other-demo")
        core.set_space("owner")
        self.assertEqual(core.get_tavily_key(), "demo")

    def test_update_does_not_undo_user_edits(self):
        keep, remove = self.note(), self.note()
        source = core.DEFAULT_SOURCES[0]
        core.save_sources([source])
        def fetch(src, pages):
            return src, [core._mk_item(src, "https://example.org/one", "test")], []
        # Simulate edits made after the original id list was read.
        original = core._db
        calls = []
        def open_db():
            calls.append(True)
            if len(calls) == 2:
                core.update_item_field(keep, {"user_note":"changed","starred":True})
                core.delete_note(remove)
            return original()
        with patch.object(core, "_fetch_source", fetch), patch.object(core, "_db", open_db):
            self.assertEqual(core.fetch_all(False)["added"], 1)
            self.assertEqual(core.fetch_all(False)["added"], 0)
        self.assertFalse(core.get_item(remove))
        self.assertEqual(core.get_item(keep)["user_note"], "changed")
        self.assertEqual(core.stats()["starred"], 1)


if __name__ == "__main__":
    unittest.main()

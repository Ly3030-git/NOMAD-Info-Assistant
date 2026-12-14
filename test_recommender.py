"""本地推荐回归。使用临时空间，不向外部服务发送测试数据。"""
import json
import os
import tempfile
import unittest
from datetime import date, timedelta
from unittest.mock import patch

import core


class RecommendationTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(core.set_space, "")
        paths = patch.multiple(core, DATA=tmp.name, SPACES=os.path.join(tmp.name, "spaces"))
        paths.start()
        self.addCleanup(paths.stop)
        core.set_space("reader")
        today = date.today()
        rows = [
            ("news", "nature", "珊瑚礁与海洋生态", 0),
            ("related", "arxiv_ai", "机器人视觉导航", 1),
            ("seed", "ieee", "Robot 视觉导航技术", 2),
            ("other", "ieee", "分布式数据库", 3),
        ]
        core.save_items([dict(id=k, title=title, source_id=s, source_name=s, always_recommend=True,
                              date=(today-timedelta(days=age)).isoformat())
                         for k, s, title, age in rows])

    def ids(self, view="recommended"):
        return [d["id"] for d in core.query_items(view)]

    def test_cross_language_content_and_reversible_feedback(self):
        self.assertEqual(self.ids(), ["news", "related", "seed", "other"])
        core.record_feedback("seed", "like")
        first = core.query_items()[0]
        self.assertEqual(first["id"], "related")
        self.assertIn("喜欢", first["why"])
        self.assertEqual(self.ids("all")[0], "news")
        core.record_feedback("seed", "dislike")
        self.assertEqual(self.ids()[0], "news")
        self.assertNotIn("seed", self.ids())
        self.assertEqual(self.ids("filtered"), ["seed"])
        self.assertIn("seed", self.ids("all"))
        core.record_feedback("seed", "neutral")
        self.assertEqual(self.ids(), ["news", "related", "seed", "other"])

    def test_negative_examples_lower_similar_items(self):
        core.record_feedback("seed", "dislike")
        self.assertLess(self.ids().index("other"), self.ids().index("related"))
        self.assertEqual(core.stats()["filtered"], 1)
        for search in (core.search_items, core.semantic_search):
            self.assertFalse(any(d["id"]=="seed" for d in search("导航", "recommended")["items"]))
            self.assertEqual(search("导航", "filtered")["items"][0]["id"], "seed")

    def test_bookmarks_favorites_and_clear(self):
        for field in ("saved", "starred"):
            core.update_item_field("seed", {field:True})
            self.assertEqual(self.ids()[0], "related")
            core.update_item_field("seed", {field:False})
            self.assertEqual(self.ids()[0], "news")
        core.update_item_field("seed", {"starred":True, "saved":True, "user_note":"保留批注"})
        core.record_feedback("seed", "dislike")
        self.assertEqual(self.ids("saved"), ["seed"])
        self.assertEqual(self.ids("starred"), ["seed"])
        core.clear_feedback()
        self.assertEqual(core.get_item("seed")["user_note"], "保留批注")
        self.assertEqual(core.stats()["feedback"], {"kept":1, "likes":0, "dislikes":0, "opens":0})
        self.assertEqual(self.ids()[0], "related")

    def test_opens_are_opt_in_and_deduplicated(self):
        self.assertFalse(core.record_feedback("seed", "open")["recorded"])
        self.assertEqual(core.stats()["feedback"]["opens"], 0)
        core.save_persona(dict(learn_opens=True))
        for _ in range(4):
            core.record_feedback("seed", "open")
        self.assertEqual(core.stats()["feedback"]["opens"], 1)
        self.assertEqual(self.ids()[0], "related")
        core.save_persona(dict(learn_opens=False))
        self.assertEqual(self.ids()[0], "news")
        core.save_persona(dict(smart=False, learn_opens=True))
        self.assertFalse(core.record_feedback("news", "open")["recorded"])
        core.record_feedback("seed", "like")
        self.assertEqual(self.ids()[0], "news")

    def test_notes_filters_and_no_leakage(self):
        note = core.add_note("Robot 视觉导航技术", "机器人视觉导航")["item"]
        self.assertFalse(core.record_feedback(note["id"], "like")["ok"])
        self.assertFalse(core.record_feedback("missing", "like")["ok"])
        core.update_item_field(note["id"], {"starred":True})
        self.assertNotIn("why", next(d for d in core.query_items() if d["id"]=="related"))
        core.save_persona(dict(care=["珊瑚礁"], strict=True, learn_opens=True))
        core.record_feedback("seed", "like")
        core.record_feedback("seed", "open")
        self.assertNotIn("related", self.ids())
        self.assertNotIn("seed", self.ids())
        for item in json.loads(core.export_items("json")["text"])["items"]:
            self.assertFalse(set(item).intersection({"opened","interest","matched","why"}))
        core.set_space("other")
        self.assertFalse(any(core.stats()["feedback"].values()))
        core.set_space("reader")
        self.assertEqual(core.stats()["feedback"]["likes"], 1)
        self.assertEqual(core.stats()["feedback"]["opens"], 1)

    def test_source_filter_and_paging(self):
        core.record_feedback("seed", "like")
        self.assertEqual([d["id"] for d in core.query_items(source="ieee")], ["seed", "other"])
        combined = core.query_items(limit=2) + core.query_items(offset=2, limit=2)
        self.assertEqual(combined, core.query_items())

    def test_cache_refreshes_after_translation_and_space_switch(self):
        core.record_feedback("seed", "like")
        before = self.ids()
        self.assertEqual(before[0], "related")
        core.save_zh_map({"news": "机器人视觉导航技术"})
        self.assertIn("喜欢", next(d for d in core.query_items() if d["id"] == "news")["why"])
        core.set_space("elsewhere")
        self.assertFalse(core.query_items())
        core.set_space("reader")
        core.record_feedback("seed", "neutral")
        self.assertEqual(self.ids()[0], "news")

    def test_single_like_does_not_boost_unrelated_articles_from_same_source(self):
        core.record_feedback("seed", "like")
        other = next(d for d in core.query_items() if d["id"] == "other")
        self.assertNotIn("why", other)


if __name__ == "__main__":
    unittest.main()

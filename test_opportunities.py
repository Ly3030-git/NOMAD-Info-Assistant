"""用固定日期和隔离的 SQLite 数据检查机会发现，无需联网。"""
import os
import tempfile
import unittest
from datetime import date
from unittest.mock import patch

import core
import opportunities as opp

TODAY = date(2026, 12, 14)


def item(key, title, summary="", **fields):
    return dict(id=key, title=title, summary=summary, source_id="campus",
                source_name="演示来源", always_recommend=True, date="2026-12-10", **fields)


class DiscoveryTest(unittest.TestCase):
    def test_deadlines_require_context(self):
        for text in ("报名截止时间为 2026年12月17日 17:00", "申请截至2026/12/17",
                     "请在2026-12-17（周四）17:00前提交申请", "报名时间：2026.12.01—2026.12.17",
                     "Register by Dec. 17, 2026", "Deadline: 17 December 2026",
                     "报名截止 2026-12-17。缴费截止 2026-12-21。"):
            with self.subTest(text=text):
                day, excerpt = opp.deadline(text)
                self.assertEqual(day, date(2026, 12, 17))
                self.assertIn(excerpt, text)

    def test_ambiguous_dates_never_count_down(self):
        for text in ("发布日期 2026年12月15日。竞赛时间为2026年12月23日",
                     "截至2026年12月14日，该比赛已有20人报名", "报名截止 12月17日",
                     "报名截止2026年2月29日", "公示截止日期 2026年12月18日",
                     "初赛报名截止2026-12-15。复赛报名截止2026-12-21。",
                     "申请截止 12月17日；投递截止 2026年12月18日"):
            with self.subTest(text=text):
                self.assertIsNone(opp.deadline(text)[0])

    def test_discovery_and_archive(self):
        rows = [
            item("cup", "机器人挑战赛开放报名", content="报名截止 2026-12-17"),
            item("job", "Summer Internship", "Apply by December 21, 2026"),
            item("lab", "实验室科研助理招募", zh="申请截止2026-12-18", user_note="报名截止 2026-12-14"),
            item("grant", "助学金申请通知", "受理截止 2026-12-14"),
            item("past", "竞赛报名通知", "报名截止 2026-12-13"),
            item("closed", "实习生招聘", "申请已经关闭"),
            item("recap", "挑战赛获奖名单公示", "报名截止 2026-12-16"),
            item("stat", "机器人竞赛已有20人报名", "截至2026年12月14日，已有20人报名"),
            item("post", "实习心得", "我的投递简历经验"),
            item("paper", "机器人实验室的最新进展"),
            dict(item("note", "人工智能竞赛报名通知"), source_id="manual", starred=True),
        ]
        board = opp.analyze(rows, {"goals": "竞赛"}, {}, TODAY)
        cards = {c["id"]: c for c in board["items"]}
        self.assertEqual(set(cards), {"cup", "job", "lab", "grant", "past", "closed"})
        self.assertEqual((board["active"], board["urgent"]), (4, 2))
        self.assertEqual(board["profile"]["inferred"], [])
        self.assertEqual(cards["cup"]["days"], 3)
        self.assertTrue(cards["cup"]["matched"])
        self.assertEqual(cards["job"]["category"], "实习")
        self.assertIsNone(cards["lab"]["days"])
        self.assertEqual(cards["grant"]["days"], 0)
        self.assertTrue(cards["past"]["expired"])
        self.assertTrue(cards["closed"]["expired"])

    def test_learning_and_opt_out(self):
        rows = [item("a", "机器人视觉导航", opened=True), item("b", "机器人", opened=True)]
        self.assertFalse(opp.profile(rows, {})["inferred"])
        only = opp.profile(rows, {"learn_opens": True})["inferred"]
        self.assertEqual([(t["topic"], t["count"]) for t in only], [("机器人", 2)])
        rows[0].update(starred=True, saved=True, interest=1)
        self.assertEqual(opp.profile(rows, {})["inferred"][0]["count"], 1)
        self.assertFalse(opp.profile(rows, {"smart": False})["inferred"])
        rows[1]["interest"] = -1
        self.assertEqual([t["topic"] for t in opp.profile(rows, {})["inferred"]], ["计算机视觉"])
        self.assertFalse(opp.profile(rows, {"ignore": "计算机视觉"})["inferred"])

    def test_filters_respect_explicit_tracking(self):
        rows = [item("a", "运动挑战赛报名", interest=-1, recommended=True),
                item("b", "数学建模竞赛报名", recommended=False),
                item("c", "机器人竞赛报名", recommended=True)]
        prefs = {"strict": True, "ignore": "机器人"}
        self.assertEqual(opp.analyze(rows, prefs, {}, TODAY)["active"], 0)
        board = opp.analyze(rows, prefs, {"b": {"tracked": True}}, TODAY)
        self.assertEqual([c["id"] for c in board["items"]], ["b"])


class TrackingTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(core.set_space, "")
        paths = patch.multiple(core, DATA=tmp.name, SPACES=os.path.join(tmp.name, "spaces"))
        paths.start()
        self.addCleanup(paths.stop)
        core.set_space("reader")
        self.cup = item("cup", "机器人挑战赛开放报名", "报名截止 2026年12月16日")
        core.save_items([self.cup, item("paper", "机器人控制研究")])

    def test_tracking_steps_digest_and_reopen(self):
        core.save_persona({"goals": "竞赛，科研；竞赛"})
        core.record_feedback("paper", "like")
        board = core.opportunity_board(TODAY)
        self.assertEqual(board["profile"]["goals"], ["竞赛", "科研"])
        card = board["items"][0]
        self.assertIn("兴趣「机器人」", card["why"])
        self.assertIn("机器人", card["steps"][1])
        for index in (0, 0, 2):
            result = core.update_opportunity("cup", "step", {"index": index, "checked": True})
        self.assertEqual(result, {"ok": True, "tracked": True, "done": 5})
        self.assertIn("  下一步　"+card["steps"][1], opp.brief(core.opportunity_board(TODAY)))
        self.assertEqual(core.update_opportunity("cup", "track", False)["done"], 5)
        core.update_opportunity("cup", "step", {"index": 1, "checked": True})
        board = core.opportunity_board(TODAY)
        self.assertEqual((board["urgent"], board["active"], opp.brief(board)), (0, 0, []))
        core.update_opportunity("cup", "step", {"index": 0, "checked": False})
        self.assertEqual(core.opportunity_board(TODAY)["urgent"], 1)

    def test_space_isolation_and_invalid_input(self):
        for invalid in ({"index": 3, "checked": True}, {"index": 0, "checked": 1},
                        {"index": False, "checked": True}, None):
            self.assertFalse(core.update_opportunity("cup", "step", invalid)["ok"])
        self.assertFalse(core.update_opportunity("missing", "track", True)["ok"])
        note = core.add_note("竞赛报名", "报名截止 2026年12月17日")["item"]
        self.assertFalse(core.update_opportunity(note["id"], "track", True)["ok"])
        core.update_opportunity("cup", "track", True)
        core.record_feedback("paper", "like")
        core.set_space("guest")
        core.save_items([self.cup])
        board = core.opportunity_board(TODAY)
        self.assertFalse(board["items"][0]["tracked"])
        self.assertFalse(board["profile"]["inferred"])
        core.set_space("reader")
        self.assertTrue(core.opportunity_board(TODAY)["items"][0]["tracked"])


if __name__ == "__main__":
    unittest.main()

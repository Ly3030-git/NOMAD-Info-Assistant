# -*- coding: utf-8 -*-
"""每日增量抓取（无界面）。可放进 Windows 任务计划程序，每天定时运行一次。"""
import core
import os

res = core.fetch_all(enrich=True)
print("NOMAD 每日更新：新增 %d 条，共 %d 条，时间 %s" %
      (res.get("added", 0), res.get("total", 0), res.get("last_fetch", "")))

# 把简报写到本地文件，方便随时查看
digest_path = os.path.join(core.DATA, "今日简报.txt")
with open(digest_path, "w", encoding="utf-8") as f:
    f.write(core.digest())
print("简报已写入：" + digest_path)

# -*- coding: utf-8 -*-
"""每日增量抓取。可用 --space 指定已经存在的个人空间。"""
import argparse
import os

import core


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--space", default="owner", help="个人设置中的空间码，省略时更新主空间")
    args = parser.parse_args()
    sid = core.safe_sid(args.space)
    if not sid or (sid != "owner" and not os.path.isdir(os.path.join(core.SPACES, sid))):
        parser.error("找不到这个空间，请核对空间码。")
    core.set_space(sid)
    res = core.fetch_all(enrich=True)
    print("NOMAD 每日更新：新增 %d 条，共 %d 条，时间 %s" %
          (res["added"], res["total"], res["last_fetch"]))
    if res["errors"]:
        print("部分来源更新失败，请在信息流查看详情。")
    with open(os.path.join(core.space_root(), "今日简报.txt"), "w", encoding="utf-8") as f:
        f.write(core.digest())


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""示例：任意 App 里搜一个关键词，然后逐屏截图 + 记录本屏文字。

用法：
    PHONE_SERIAL=... python demo/scan_search.py <包名> <关键词> [屏数]

为什么这么写：
- 不用固定坐标点搜索框，而是先读屏找到"搜索"这个控件再点；
- 每滚一屏重新读一次文字，用来判断是否已到底（连续两屏文字相同即视为到底）。
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pa.screen import Screen, SHOT_DIR  # noqa: E402


def main():
    pkg = sys.argv[1] if len(sys.argv) > 1 else None
    kw = sys.argv[2] if len(sys.argv) > 2 else "test"
    pages = int(sys.argv[3]) if len(sys.argv) > 3 else 5
    if not pkg:
        print(__doc__)
        return

    s = Screen()
    print("当前前台:", s.focus())
    if not s.guard(pkg):
        print("无法把 %s 拉到前台" % pkg)
        return
    time.sleep(1)

    if not s.tap_item("搜索", double_check=False)["ok"]:
        print("界面上找不到'搜索'入口")
        return
    time.sleep(1.2)

    edits = s.snapshot()["edits"]
    if not edits:
        print("搜索页没有读到输入框")
        return
    s.d(focused=True).set_text(kw)
    time.sleep(0.8)
    s.d.press("enter")
    time.sleep(2.2)

    last_text = None
    for i in range(pages):
        shot = s.see("scan_%d" % i, os.path.join(SHOT_DIR, "scan_%d.png" % i))
        texts = [n["text"] for n in s.nodes() if n["text"]][:8]
        print("第%d屏 截图=%s 首行=%s" % (i + 1, shot, texts))
        if texts == last_text:
            print("两屏文字相同，已到底")
            break
        last_text = texts
        s.scroll("up", steps=1)
        time.sleep(1.2)
    print("完成")


if __name__ == "__main__":
    main()

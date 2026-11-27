# -*- coding: utf-8 -*-
"""示例流程：批量进入聊天列表里的群，完成"群打卡"这类隐藏较深的功能。

这不是"坐标脚本"，每一步都先读屏：
  列表页 -> 逐行点进群 -> 点「＋」-> 若「打卡」不在首屏则横滑一屏 -> 点「打卡」
  -> 读卡片上的状态（已打卡/未打卡）-> 未打卡就点按钮 -> 按返回键逐层退回列表

为什么值得看：
- 隐藏功能在「＋」面板的第二页，屏幕上没有可读文字告诉你"还要再滑一屏"，
  只能靠"找不到就滑一屏再找"这种读屏循环解决；
- 打卡完成后卡片会自动收起，返回键次数必须按页面状态计算，不能固定按两次，
  否则会一路退到桌面；
- 列表行是群组预览，可能几分钟就被新消息顶掉，因此每次出错都要重新回到列表。

注意：本流程仅作技术演示（隐藏功能入口、返回次数按状态计算）。批量自动化第三方 App
前请确认其用户协议；多数社交平台禁止脚本批量操作，账号可能被限制。不要用于刷量、
批量注册或绕过风控。

运行：PHONE_SERIAL=... python -m pa.flows.qq_qiandao [最多处理几个群]
"""
import json
import os
import sys
import time

from ..screen import Screen

PKG = "com.tencent.mobileqq"
PLUS = "更多功能"
ENTRY = "打卡"
BUTTON = "立即打卡"
DONE_MARKS = ("已成功打卡", "今日已成功打卡")
SKIP_MARKS = ("今日第", "已打卡")

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache", "coords.json")
LOGDIR = os.path.join(HERE, "logs")


class GroupCheckin:
    def __init__(self, screen=None, limit=0):
        self.s = screen or Screen()
        self.limit = limit
        self.pos = {}
        self.result = {}
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        if os.path.exists(CACHE):
            try:
                with open(CACHE, encoding="utf-8") as fh:
                    self.pos = json.load(fh)
            except Exception:
                self.pos = {}

    # ---------- 列表 ----------
    def back(self, wait=0.35):
        self.s.d.press("back")
        time.sleep(wait)

    def at_list(self, nodes=None):
        return any("快捷入口" in (n["text"] + n["desc"]) for n in (nodes or self.s.nodes()))

    def ensure_list(self, tries=4):
        self.s.d.app_start(PKG)
        for _ in range(tries):
            if self.at_list():
                return True
            self.back()
        return self.at_list()

    def rows(self, nodes=None):
        """聊天列表里的每一行：可点、宽度占大半屏、高度大于 150px。"""
        out = []
        for n in (nodes or self.s.nodes()):
            if not n["click"]:
                continue
            if n["b"][2] - n["b"][0] < 300 or n["b"][3] - n["b"][1] < 150:
                continue
            d = n["desc"]
            if not d or d in ("搜索", "快捷入口", "账户及设置"):
                continue
            name = d.split(", ,")[0].strip()
            if name:
                out.append({"name": name, "desc": d, "node": n})
        return out

    def scroll_top(self, loops=5):
        if not self.s.snapshot()["scrolls"]:
            return
        for _ in range(loops):
            rs = self.rows()
            if not rs or rs[0]["node"]["cy"] < self.s.d.window_size()[1] * 0.33:
                return
            self.s.scroll("down", steps=1)

    def swipe_grid(self, direction="left"):
        """「＋」面板整页横滑：按屏幕尺寸算，不写死某台机器的坐标。"""
        w, h = self.s.d.window_size()
        y = int(h * 0.76)
        if direction == "left":
            self.s.d.swipe(int(w * 0.88), y, int(w * 0.10), y, 0.25)
        else:
            self.s.d.swipe(int(w * 0.10), y, int(w * 0.88), y, 0.25)
        time.sleep(0.4)

    # ---------- 单个群 ----------
    def one(self, row):
        t0 = time.time()
        n = row["node"]
        self.s.d.click(n["cx"], n["cy"])
        time.sleep(0.95)

        plus = self.s.tap_item(PLUS, double_check=False)
        if not plus.get("ok"):
            cached = self.pos.get("plus")
            if not cached:
                return "no-plus-entry", time.time() - t0
            self.s.d.click(cached[0], cached[1])
        else:
            self.pos["plus"] = plus["at"]
        time.sleep(0.55)

        hit = self.s.tap_item(ENTRY, exact=True, double_check=False)
        if not hit.get("ok"):
            self.swipe_grid("left")
            hit = self.s.tap_item(ENTRY, exact=True, double_check=False)
        if not hit.get("ok"):
            self.back()
            self.back()
            return "no-checkin-entry", time.time() - t0
        time.sleep(0.8)

        nodes = self.s.nodes()
        if any(m in (x["text"] + x["desc"]) for m in DONE_MARKS for x in nodes):
            self.back()
            self.back()
            return "already", time.time() - t0

        btn = self.s.tap_item(BUTTON, exact=True, double_check=False)
        if not btn.get("ok"):
            self.back()
            self.back()
            return "no-button", time.time() - t0
        time.sleep(0.85)

        # 卡片会自己收起：先回群聊，再回列表，绝不按第三次返回
        self.back()
        self.back(0.45)
        return "done", time.time() - t0

    # ---------- 批量 ----------
    def run(self):
        if not self.ensure_list():
            print("无法回到目标 App 的消息列表")
            return
        self.scroll_top()
        target = self.rows()
        if self.limit:
            target = target[:self.limit]

        t_all = time.time()
        for i, row in enumerate(target, 1):
            if any(m in row["desc"] for m in SKIP_MARKS):
                self.result[row["name"]] = "skip(已打卡)"
                print("[%d/%d] %s -> 跳过" % (i, len(target), row["name"]), flush=True)
                continue
            print("[%d/%d] %s" % (i, len(target), row["name"]), flush=True)
            try:
                res, dt = self.one(row)
            except Exception as exc:  # 任何异常都要先回到列表再继续
                res, dt = "error:%s" % exc, 0.0
                self.ensure_list()
            self.result[row["name"]] = res
            print("    -> %s (%.1fs)" % (res, dt), flush=True)
            if not self.at_list():
                self.ensure_list()
            self.scroll_top()

        took = round(time.time() - t_all, 1)
        summary = {
            "finished_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "groups": len(self.result),
            "total_seconds": took,
            "result": self.result,
        }
        os.makedirs(LOGDIR, exist_ok=True)
        path = os.path.join(LOGDIR, "run_%s.json" % time.strftime("%Y%m%d_%H%M%S"))
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(summary, fh, ensure_ascii=False, indent=2)
        with open(CACHE, "w", encoding="utf-8") as fh:
            json.dump(self.pos, fh, ensure_ascii=False, indent=2)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        print("log:", path)


if __name__ == "__main__":
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    GroupCheckin(limit=limit).run()

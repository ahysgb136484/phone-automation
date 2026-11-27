# -*- coding: utf-8 -*-
"""屏幕理解层：先读屏，再动手。

设计原则
1. 前台判定用 dumpsys window 的 mCurrentFocus，不用 app_current()。后者在部分机型上会
   报上一个应用，导致"以为在目标 App 里"的误判。
2. 读屏结果先压成可点清单（labels / clicks / scrolls / edits），给上层或模型读；
   坐标只作为清单里的一项，不作为唯一依据。
3. 每个动作之后回读一次，判断页面有没有变化。
4. 滚动必须落在真实的可滚动容器上，而不是整屏瞎滑。

环境变量
    PHONE_SERIAL     设备序列号，必填，例如 192.168.1.5:5555
    ADB_BIN          adb 可执行文件路径，默认 adb（需在 PATH 中）
    PHONE_SHOT_DIR   截图目录，默认系统临时目录
"""
import os
import subprocess
import tempfile
import time
from xml.etree import ElementTree as ET

import uiautomator2 as u2

ADB_BIN = os.environ.get("ADB_BIN", "adb")
SHOT_DIR = os.environ.get("PHONE_SHOT_DIR") or tempfile.gettempdir()


def serial_from_env():
    s = os.environ.get("PHONE_SERIAL")
    if not s:
        raise RuntimeError(
            "请先设置环境变量 PHONE_SERIAL（adb devices 里的序列号，"
            "例如 192.168.1.5:5555 或 emulator-5554）"
        )
    return s


def _bounds(text):
    """把 "[x1,y1][x2,y2]" 解析成四元组。"""
    try:
        a, b = text.strip("[]").split("][")
        x1, y1 = [int(v) for v in a.split(",")]
        x2, y2 = [int(v) for v in b.split(",")]
        return x1, y1, x2, y2
    except Exception:
        return 0, 0, 0, 0


class Screen:
    def __init__(self, serial=None):
        self.serial = serial or serial_from_env()
        self.d = u2.connect(self.serial)

    # ---------- 前台 ----------
    def focus(self):
        """当前拥有输入焦点的窗口，形如 com.xxx/.MainActivity。"""
        out = subprocess.run(
            [ADB_BIN, "-s", self.serial, "shell", "dumpsys", "window"],
            capture_output=True, text=True, encoding="utf-8", errors="ignore",
        ).stdout
        for line in out.splitlines():
            if "mCurrentFocus" in line:
                return line.split("mCurrentFocus=")[-1].strip()
        return ""

    def guard(self, pkg, wait=2.5):
        """确保目标 App 在前台，不在就拉起来，返回是否成功。"""
        if pkg in self.focus():
            return True
        self.d.app_start(pkg)
        time.sleep(wait)
        return pkg in self.focus()

    # ---------- 读屏 ----------
    def nodes(self):
        """把控件树解析成结构化列表。"""
        root = ET.fromstring(self.d.dump_hierarchy())
        out = []
        for n in root.iter("node"):
            x1, y1, x2, y2 = _bounds(n.get("bounds") or "")
            out.append({
                "text": (n.get("text") or "").strip(),
                "desc": (n.get("content-desc") or "").strip(),
                "cls": n.get("class") or "",
                "pkg": n.get("package") or "",
                "click": n.get("clickable") == "true",
                "scroll": n.get("scrollable") == "true",
                "b": (x1, y1, x2, y2),
                "cx": (x1 + x2) // 2,
                "cy": (y1 + y2) // 2,
            })
        return out

    def snapshot(self):
        """给上层看的精简结构：可点项、可滚区、输入框。"""
        ns = self.nodes()
        labels = [n["text"] or n["desc"] for n in ns
                  if (n["text"] or n["desc"]) and len(n["text"] or n["desc"]) <= 24]
        clicks = []
        for n in ns:
            t = (n["text"] or n["desc"])[:24]
            if n["click"] and t:
                clicks.append({"t": t, "xy": [n["cx"], n["cy"]], "b": n["b"]})
        scrolls = [{"b": n["b"], "xy": [n["cx"], n["cy"]]} for n in ns if n["scroll"]]
        if not scrolls:
            # 没有明确 scrollable 的容器时，用"高大于 900px 的区域"兜底
            scrolls = [{"b": n["b"], "xy": [n["cx"], n["cy"]]} for n in ns
                       if n["b"][3] - n["b"][1] > 900]
        edits = [{"xy": [n["cx"], n["cy"]], "b": n["b"]} for n in ns if "EditText" in n["cls"]]
        return {
            "focus": self.focus(),
            "labels": labels[:30],
            "clicks": clicks[:30],
            "scrolls": scrolls[:3],
            "edits": edits[:2],
        }

    def see(self, tag="view", path=None):
        """截图落盘并返回路径，供人或模型查看。"""
        path = path or os.path.join(SHOT_DIR, "%s.png" % tag)
        self.d.screenshot(path)
        return path

    # ---------- 动作 ----------
    def tap_item(self, text, exact=False, double_check=True):
        """按文字/描述点击，并可回读校验页面是否变化。"""
        ns = self.nodes()
        hits = [n for n in ns if text in (n["text"] + n["desc"])]
        if exact:
            hits = [n for n in ns if text == n["text"] or text == n["desc"]]
        if not hits:
            return {"ok": False, "why": "not-found"}
        n = hits[0]
        self.d.click(n["cx"], n["cy"])
        time.sleep(0.6)
        if not double_check:
            return {"ok": True, "at": [n["cx"], n["cy"]], "text": text}
        after = {(x["text"] + x["desc"]) for x in self.nodes()}
        still_same = (n["text"] or n["desc"]) in after and text in after
        return {"ok": True, "at": [n["cx"], n["cy"]], "still_same_page": still_same}

    def scroll(self, direction="up", which=0, steps=1, duration=0.35, wait=0.7):
        """在真实可滚动容器内滑动。direction=up 表示内容向上翻（看到更下面的内容）。"""
        snap = self.snapshot()
        sc = snap["scrolls"][which] if snap["scrolls"] else {"b": (0, 200, 1080, 1800)}
        x1, y1, x2, y2 = sc["b"]
        cx = (x1 + x2) // 2
        for _ in range(steps):
            if direction == "up":
                self.d.swipe(cx, int(y1 + (y2 - y1) * 0.78), cx, int(y1 + (y2 - y1) * 0.25), duration)
            else:
                self.d.swipe(cx, int(y1 + (y2 - y1) * 0.25), cx, int(y1 + (y2 - y1) * 0.78), duration)
            time.sleep(wait)
        return sc["b"]

    def find_scroll_until(self, text, max_steps=6, direction="up"):
        """边滚边找，找到返回 True。"""
        for _ in range(max_steps):
            if any(text in (n["text"] + n["desc"]) for n in self.nodes()):
                return True
            self.scroll(direction)
        return False


if __name__ == "__main__":
    s = Screen()
    print("focus:", s.focus())
    snap = s.snapshot()
    print("labels:", snap["labels"][:10])
    print("scrolls:", snap["scrolls"])
    print("edits:", snap["edits"])

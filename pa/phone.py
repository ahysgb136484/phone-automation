# -*- coding: utf-8 -*-
"""基础动作层：控件树为主，OpenCV 模板匹配兜底。

适用场景：目标控件在控件树里能读到（有 text / content-desc）时，优先按文字定位；
控件树读不到（Flutter/WebView/游戏画面/图片按钮）时，退回模板匹配。

环境变量
    PHONE_SERIAL     设备序列号，必填
    ADB_BIN          adb 路径，默认 adb
    PHONE_TEMPLATE_DIR  模板目录，默认 ./templates
"""
import os
import time
from xml.etree import ElementTree as ET

import numpy as np
import uiautomator2 as u2

from .screen import serial_from_env, _bounds

TEMPLATE_DIR = os.environ.get("PHONE_TEMPLATE_DIR") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "templates"
)


class Phone:
    def __init__(self, serial=None):
        self.serial = serial or serial_from_env()
        self.d = u2.connect(self.serial)
        os.makedirs(TEMPLATE_DIR, exist_ok=True)

    # ---------- 基础 ----------
    def info(self):
        return self.d.info

    def app(self):
        return self.d.app_current()

    def start(self, pkg, wait=2.0):
        if self.app().get("package") != pkg:
            self.d.app_start(pkg)
            time.sleep(wait)

    def back(self, wait=0.6):
        self.d.press("back")
        time.sleep(wait)

    def tap(self, x, y, wait=0.0):
        self.d.click(x, y)
        if wait:
            time.sleep(wait)

    def swipe(self, x1, y1, x2, y2, dur=0.3, wait=0.5):
        self.d.swipe(x1, y1, x2, y2, dur)
        time.sleep(wait)

    def text(self, s):
        self.d.send_keys(s)

    # ---------- 控件树 ----------
    def nodes(self):
        root = ET.fromstring(self.d.dump_hierarchy())
        out = []
        for n in root.iter("node"):
            x1, y1, x2, y2 = _bounds(n.get("bounds") or "")
            out.append({
                "text": n.get("text") or "",
                "desc": n.get("content-desc") or "",
                "cls": n.get("class") or "",
                "rid": n.get("resource-id") or "",
                "click": n.get("clickable") == "true",
                "b": (x1, y1, x2, y2),
                "cx": (x1 + x2) // 2,
                "cy": (y1 + y2) // 2,
            })
        return out

    @staticmethod
    def _match(n, kw, exact, fields):
        for f in fields:
            v = n[f]
            if exact:
                if v == kw:
                    return True
            elif kw in v:
                return True
        return False

    def find(self, kw, exact=False, clickable=None, fields=("text", "desc"), nodes=None):
        ns = nodes if nodes is not None else self.nodes()
        hits = []
        for n in ns:
            if clickable is not None and n["click"] != clickable:
                continue
            if self._match(n, kw, exact, fields):
                hits.append(n)
        return hits

    def tap_text(self, kw, exact=True, fields=("text", "desc"), wait=0.8, timeout=1, nodes=None):
        for _ in range(timeout):
            hits = self.find(kw, exact, True, fields, nodes)
            if hits:
                n = hits[0]
                self.tap(n["cx"], n["cy"], wait)
                return n
            time.sleep(0.4)
            nodes = None
        return None

    def has(self, kw, exact=True, nodes=None):
        return bool(self.find(kw, exact, None, ("text", "desc"), nodes))

    # ---------- 视觉兜底 ----------
    def shot(self, path=None, scale=1.0):
        img = self.d.screenshot()
        arr = np.array(img)
        if scale != 1.0 or path:
            import cv2
            if scale != 1.0:
                arr = cv2.resize(arr, None, fx=scale, fy=scale)
            if path:
                cv2.imwrite(path, cv2.cvtColor(arr, cv2.COLOR_RGB2BGR))
        return arr

    def find_template(self, name, threshold=0.85):
        """在截图里找模板图，返回屏幕原分辨率坐标与相似度；找不到返回 None。"""
        import cv2
        tpl_path = os.path.join(TEMPLATE_DIR, name)
        if not os.path.exists(tpl_path):
            return None
        tpl = cv2.imread(tpl_path)
        img = self.shot()
        if img is None or tpl is None:
            return None
        img_bgr = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
        res = cv2.matchTemplate(img_bgr, tpl, cv2.TM_CCOEFF_NORMED)
        _, maxv, _, maxloc = cv2.minMaxLoc(res)
        if maxv < threshold:
            return None
        h, w = tpl.shape[:2]
        return (maxloc[0] + w // 2, maxloc[1] + h // 2, maxv)

    def tap_template(self, name, threshold=0.85, wait=0.8):
        pos = self.find_template(name, threshold)
        if not pos:
            return None
        self.tap(pos[0], pos[1], wait)
        return pos

    def save_template(self, name, x, y, w, h):
        """从当前屏幕截一块存成模板，供以后兜底匹配。"""
        import cv2
        img = self.shot()
        crop = cv2.cvtColor(img[y:y + h, x:x + w], cv2.COLOR_RGB2BGR)
        path = os.path.join(TEMPLATE_DIR, name)
        cv2.imwrite(path, crop)
        return path


if __name__ == "__main__":
    p = Phone()
    print("device:", p.info())
    print("app:", p.app())
    for n in p.nodes()[:15]:
        print(n["b"], repr((n["text"] or n["desc"])[:24]), n["click"])

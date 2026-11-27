# phone-automation

用 Python + ADB 操控真实 Android 手机的一套最小脚手架。不依赖 Appium，不写死坐标，核心是一句话：

> **每做一步之前先读屏，做完之后回读校验。**

## 为什么不用现成的方案

| 常见做法 | 问题 |
| --- | --- |
| 按固定坐标点击 | 换机型、换分辨率、App 改版就全废 |
| 只靠 OpenCV 模板匹配 | 只能回答"像素在哪"，回答不了"现在是什么页面、该不该继续往下滑" |
| 录制回放 | 录的是"上一次的路径"，遇到弹窗、加载、已完成的提示就卡住 |

这套方案把"读屏"当成主路径：控件树给出文字和可点区域，坐标只是其中一项数据；模板匹配只用来兜底控件树读不到的地方（Flutter、WebView、图片按钮）。

## 结构

```
pa/
  screen.py          屏幕理解层：前台判定、控件树解析、可点清单、按容器滚动
  phone.py           动作层：启动/返回/点击/滑动/输入，OpenCV 模板兜底
  flows/qq_qiandao.py 示例流程：批量完成隐藏在「＋」面板第二页的功能
demo/
  scan_search.py     示例：任意 App 搜索关键词后逐屏截图并记录文字
```

## 快速开始

```bash
pip install -r requirements.txt

# 手机开 USB 调试或无线调试，先确认 adb 能看到设备
adb devices

# 必须设置设备序列号，否则直接报错，不会去猜
export PHONE_SERIAL=192.168.1.5:5555     # Windows: set PHONE_SERIAL=...

python -m pa.screen                     # 打印当前前台、可点项、可滚区、输入框
python -m pa.flows.qq_qiandao 3         # 最多处理 3 个会话
python demo/scan_search.py com.tencent.mobileqq "机械键盘" 5
```

可选环境变量：`ADB_BIN`（adb 路径，默认 `adb`）、`PHONE_SHOT_DIR`（截图目录，默认系统临时目录）、`PHONE_TEMPLATE_DIR`。

## 三个核心 API

```python
from pa.screen import Screen

s = Screen()
print(s.focus())                 # com.xxx/.MainActivity，不用 app_current()，那个会误报
snap = s.snapshot()              # {focus, labels, clicks, scrolls, edits}
s.tap_item("立即打卡")             # 按文字点，点完回读，告诉你页面变没变
s.scroll("up", steps=1)          # 在真实 scrollable 容器内滑，不是整屏瞎滑
s.find_scroll_until("下一页")      # 边滚边找
```

```python
from pa.phone import Phone

p = Phone()
p.tap_text("搜索")                # 控件树里按文字找
p.tap_template("btn_send.png")   # 控件树读不到时，模板兜底
p.save_template("btn_send.png", x, y, w, h)   # 从当前屏幕截一块存成模板
```

## 已知局限（这些坑是实际踩出来的）

1. **前台判定**：`uiautomator2` 的 `app_current()` 在部分机型上会返回上一个应用；这里改用 `dumpsys window` 里的 `mCurrentFocus`。
2. **悬浮窗抢焦点**：装了悬浮输入条之类的 App，会让 `dump_hierarchy()` 里混进别的应用的节点，表现为"点到了但没有反应"。排查方法：先看 `focus()` 是不是目标包名。
3. **中文输入**：`adb shell input text` 只支持 ASCII；中文一律走 `set_text()`，不要用 `keyevent` 拼。
4. **uiautomator 服务崩溃**：长时间运行后偶发（日志里能看到 `libaaudio_internal.so`），恢复办法是 `am force-stop com.github.uiautomator` 后重连。
5. **Flutter / WebView 页面**：控件树里元素很少甚至为空，只能靠模板匹配或截图识别，稳定性明显下降。
6. **滚动到底的判断**：没有通用的"到底"信号，只能比较前后两屏文字是否相同，会有误判。
7. **坐标缓存**：`flows/` 里缓存过坐标以减少读屏次数，App 改版后缓存会失效，需要删掉 `cache/coords.json` 重跑。
8. **系统限制**：Android 10+ 的后台启动、Android 11+ 的包可见性，都会让"拉起目标 App"这一步失败，需要手动授予对应权限。

## 关于隐私

- 仓库里没有任何设备序列号、账号、聊天内容、路径；设备信息一律走环境变量。
- 运行时的截图、日志（含页面文字，可能包含聊天记录）默认写到 `logs/`、`cache/` 和系统临时目录，已在 `.gitignore` 中排除。
- 如果要把日志分享给别人，先自己过一遍内容。

## 关于合规

`pa/flows/qq_qiandao.py` 只作**技术演示**：展示"如何进入隐藏较深的功能、如何按状态决定返回次数"这两类问题怎么解，它不是给某个平台定制的运营工具。

- 自动化操作第三方 App 前，请先确认该 App 的用户协议是否允许；多数社交、电商平台明确禁止脚本批量操作，账号可能被限制或封禁。
- 不要用它做刷量、批量注册、营销骚扰或绕过风控，这些不只是违反协议，在国内还可能触犯法律。
- 外卖/打车/购物类平台的自动化下单同样有风控与合规风险，接单时请如实告知客户，别把"能跑通"包装成"能长期稳定跑"。
- 建议只在**自己拥有或已获授权**的设备与账号上运行，并避免处理他人隐私数据。

## 依赖与出处

这个仓库的代码是自己写的，但下列东西来自公开项目，它们的协议与作者不属于本仓库：

| 依赖 | 版本 | 协议 | 用途 | 在本仓库中的形态 |
| --- | --- | --- | --- | --- |
| [uiautomator2](https://github.com/openatx/uiautomator2) | >=3.0.0 | Apache-2.0 | 设备连接、点击/滑动/输入、控件树抓取 | 通过 pip 安装，仅 import 调用，未复制其源码 |
| [OpenCV](https://github.com/opencv/opencv-python) | >=4.8.0 | Apache-2.0 | 模板匹配（`matchTemplate` + `minMaxLoc`） | 同上，用法参考官方文档的 `Template Matching` 示例 |
| [NumPy](https://github.com/numpy/numpy) | >=1.24.0 | BSD-3-Clause | 截图数组运算 | 同上 |

技术思路层面的来源（代码非复制）：

- 用 `dumpsys window` 的 `mCurrentFocus` 判断前台，替代 `app_current()` 的误报——Android 平台自带的调试命令，社区 issue 里被反复提及的已知问题。
- "控件树优先、视觉兜底"的分层，是 Android 自动化领域的常见做法，非本仓库首创。
- `[x1,y1][x2,y2]` 的 bounds 字符串格式来自 Android UIAutomator 的节点描述，本仓库只做了字符串解析。

MIT License **仅覆盖本仓库自有代码**，第三方依赖各自遵循上表协议。

## License

MIT

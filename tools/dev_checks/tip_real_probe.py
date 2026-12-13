# -*- coding: utf-8 -*-
"""真机探针：悬停提示的**存活时长**（v1.9.31）。

用户反馈「悬停出现的内容消失得特别快」。根因是 `QToolTip` 的 `QTipLabel` 是 Qt
自己管理的顶层窗口，实测**显示后约 0.7 秒自行收起**（期间 `QToolTip.hideText()`
调用计数为 0 —— 不是我们的代码收的）。v1.9.31 换成自绘 `ui/tipbox.py::TipBox`，
显示 / 隐藏完全由悬停状态驱动。

这组必须在真机跑（offscreen 收不到无按键 hover），且只能量「时间」——
所以逐 50ms 采样提示可见性：

  ① 悬停「今日卦象」框 → 200ms 停驻后提示出现；
  ②ऀ 光标停住不动 **3 秒** → 提示**始终可见**（旧实现 0.7s 就没了）；
  ③ 提示不遮光标（矩形不含光标点）；
  ④ 移出方框 → 0.35s 内隐藏；
  ⑤ 悬停「感情」卡 → 提示给出**完整建议**（长于卡内可见文本），2 秒后仍在；
  ⑥ 提示实例复用（不每次新建顶层窗口）。

⚠ 必须真机；会显示窗口并移动鼠标约 12 秒。
⚠ 注入要点：先把光标挪到窗口**外面**再挪进来 —— 「进入窗口」那一次移动不产生
   WM_MOUSEMOVE，否则 hover 全组假失败（见 SKILL「真实鼠标拖动验收」）。
"""
import ctypes
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
os.environ.pop("QT_QPA_PLATFORM", None)

from PySide6.QtWidgets import QApplication                                # noqa: E402

from _box import make_box                                                 # noqa: E402

BOX = make_box("_tip_real")
SETTINGS = os.path.join(BOX, "settings.json")

app = QApplication.instance() or QApplication([])

from calendar_app import fonts as _fonts                                  # noqa: E402
_fonts.install_fonts()

import ui.theme as _uit                                                   # noqa: E402
import ui_main as _uim                                                    # noqa: E402

_uim.SETTINGS_PATH = SETTINGS
_uit.SETTINGS_PATH = SETTINGS

from ui_main import MainWindow                                            # noqa: E402
from ui.page import CalendarPage                                          # noqa: E402

user32 = ctypes.windll.user32
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]

R = []


def ck(name, cond, detail=""):
    R.append((name, bool(cond), detail))


def pump(sec):
    t = time.time()
    while time.time() - t < sec:
        app.processEvents()
        time.sleep(0.008)


win = MainWindow()
win._scale = 0.85
win._apply_geometry()
win.move(260, 40)
win.show()
pump(1.0)
page = win.page
# v1.9.33：探针窗口自己置顶 —— 用户在机器上操作（切窗口 / 移鼠标）时
# `SetForegroundWindow` 会失败，注入的 hover 全部落空，表现为「提示完全不出现」
# 的**假失败**（实测同一份代码 10/10 与 7/10 交替）。
# ⚠ 必须用**原生 SetWindowPos**，不能 `setWindowFlag(WindowStaysOnTopHint)`：
# 后者会销毁并重建原生窗口，`_apply_geometry()` 之前算好的几何全部失效、坐标算错。
user32.SetWindowPos.argtypes = [ctypes.c_void_p,
                                ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, ctypes.c_uint]
HWND_TOPMOST, SWP_NOSIZE, SWP_NOMOVE = -1, 0x0001, 0x0002
user32.SetWindowPos(int(win.winId()), HWND_TOPMOST, 0, 0, 0, 0,
                    SWP_NOSIZE | SWP_NOMOVE)
win.raise_()
win.activateWindow()
pump(0.4)
user32.SetForegroundWindow(int(win.winId()))
pump(0.4)
user32.SetCursorPos(2, 2)
pump(0.30)


def page_global(lx, ly):
    s = win._scale
    tl = win.mapToGlobal(win._page_rect_in_window().topLeft())
    return (tl.x() + int(round(lx * s)), tl.y() + int(round(ly * s)))


def hover(lx, ly):
    x, y = page_global(lx, ly)
    user32.SetCursorPos(x, y)
    pump(0.25)
    user32.SetCursorPos(x + 1, y + 1)     # 首个移动只用于「进入窗口」，Qt 不当 hover 派发
    pump(0.30)
    return x + 1, y + 1


def tip_visible():
    tip = getattr(page, "_tip", None)
    return bool(tip is not None and tip.isVisible())


def visible_duration(secs):
    """逐 50ms 采样：返回 (首次可见时刻, 出现后"消失"的次数, 出现后采样数)。"""
    t0 = time.time()
    first = None
    blink = 0
    after = 0
    while time.time() - t0 < secs:
        app.processEvents()
        if tip_visible():
            if first is None:
                first = time.time() - t0
            else:
                after += 1
        else:
            if first is not None:
                blink += 1
        time.sleep(0.048)
    return first, blink, after


# ---------- ①②③ 卦象框 ----------
g = CalendarPage.GUA_RECT
cx, cy = hover(g.center().x(), g.center().y())
first, blink, after = visible_duration(3.6)
ck("① 悬停卦象框 → 提示出现（200ms 停驻）",
   first is not None and first < 1.5, "首次可见 %.2fs" % (first if first else -1))
ck("② 光标不动 3.6s → 提示始终可见（旧 QToolTip 0.7s 就没了）",
   blink == 0 and after > 50, "出现后 %d 次消失 / %d 采样可见" % (blink, after))
tip = page._tip
from PySide6.QtCore import QPoint                                         # noqa: E402
ck("③ 提示不遮光标",
   tip is not None and not tip.geometry().contains(QPoint(cx, cy)),
   "tip=%s cursor=(%d,%d)" % (tip.geometry() if tip else None, cx, cy))
ck("③ 提示文案是卦象解释（含卦名 / 上下卦）",
   tip is not None and "卦（" in tip.text_now() and "上" in tip.text_now(),
   tip.text_now()[:16].replace("\n", "/") if tip else "(无提示)")

# ---------- ④ 移出 → 收起 ----------
user32.SetCursorPos(cx + 260, cy + 260)
pump(0.35)
ck("④ 移出命中区 → 0.35s 内收起", not tip_visible())

# ---------- ⑤ 建议卡：完整内容 + 长时间停留 ----------
advs = page._advice_rects()
card = dict(advs).get("感情") or advs[0][1]
ax, ay = hover(card.center().x(), card.center().y())
first2, blink2, after2 = visible_duration(2.6)
full = page.info["advice"].get("感情", "")
ck("⑤ 悬停「感情」卡 → 提示出现", first2 is not None and first2 < 1.5,
   "首次可见 %.2fs" % (first2 if first2 else -1))
ck("⑤ 提示给出完整建议（与 info['advice'] 一致、长于卡内可见文本）",
   tip is not None and tip.text_now() == full and len(full) > 8,
   "%d 字" % len(tip.text_now()) if tip else "(无提示)")
ck("⑤ 停留 2.6s 仍可见（不会自己消失）", blink2 == 0 and after2 > 35,
   "出现后 %d 次消失 / %d 采样可见" % (blink2, after2))

# ---------- ⑥ 复用同一个顶层窗口 ----------
_tip_id = id(page._tip)
hover(CalendarPage.GUA_RECT.center().x(), CalendarPage.GUA_RECT.center().y())
ck("⑥ 提示实例复用（不每次新建顶层窗口）", id(page._tip) == _tip_id)

# ---------- ⑦ 按下即收 ----------
user32.mouse_event(0x0002, 0, 0, 0, 0)
pump(0.10)
user32.mouse_event(0x0004, 0, 0, 0, 0)
pump(0.15)
ck("⑦ 按下鼠标即收起提示", not tip_visible())

page._hide_tip()
win.hide()
pump(0.2)

failed = [n for n, c, _ in R if not c]
for nm, c, dt in R:
    print("%s %s  :: %s" % ("PASS" if c else "FAIL", nm, dt))
print("\n==== 悬停提示真机探针 (v%s) ==== total=%d passed=%d failed=%d"
      % (__import__("calendar_app.version", fromlist=["x"]).APP_VERSION,
         len(R), len(R) - len(failed), len(failed)))
if failed:
    print("FAILED:", failed)
app.quit()
sys.exit(1 if failed else 0)

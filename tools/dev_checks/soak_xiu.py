# -*- coding: utf-8 -*-
"""二十八宿星图「久开消失」soak 实测（v1.9.28）。

现象（用户 2026-11-08 截图）：软件开启久了以后，「颜色」卡片右侧那一格的
**星图消失成空白纸面**，而同一格里由 `drawText` 画的宿名「虚日鼠」仍在。

⇒ 只有 `drawPixmap` 那一笔丢了，说明 `ui.theme.xiu_pixmap()` 返回了 null pixmap。
本探针据此逐项排查：

  ① 28 宿轮转：每天都能取到非空 pixmap，且画面上真有墨迹；
  ② 长跑：连续 repaint N 帧（模拟久开），星图墨迹不得归零；
  ③ 资源：GDI / USER 句柄与 RSS 的增长趋势（handle leak 会让 QPixmap 建不出来）；
  ④ 缓存诊断：`_XIU_INDEX` 条目数、`_XIU_SRC_CACHE` 里 None 的个数、
     `_XIU_PIX_CACHE` 里 null pixmap 的个数（根因候选：**null 被永久缓存**）；
  ⑤ 素材可达性：运行到后期再 `QImage(path)` 一次，看是否还能读。

用法：``python tools/dev_checks/soak_xiu.py [frames]``（默认 3000）
"""
import ctypes
import os
import sys
import time
from ctypes import wintypes
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from PySide6.QtCore import QRect                                  # noqa: E402
from PySide6.QtGui import QImage                                  # noqa: E402
from PySide6.QtWidgets import QApplication                        # noqa: E402

from _box import make_box                                         # noqa: E402

FRAMES = int(sys.argv[1]) if len(sys.argv) > 1 else 3000

BOX = make_box("_soak")
SETTINGS = os.path.join(BOX, "settings.json")

app = QApplication.instance() or QApplication([])
from calendar_app import fonts as _fonts                          # noqa: E402
_fonts.install_fonts()

import ui.theme as _uit                                           # noqa: E402
import ui_main as _uim                                            # noqa: E402
from ui_main import MainWindow                                    # noqa: E402

_uim.SETTINGS_PATH = SETTINGS
_uit.SETTINGS_PATH = SETTINGS

R = []


def ck(name, cond, detail=""):
    R.append((name, bool(cond), detail))


# ---------- 进程资源 ----------
_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_u32 = ctypes.WinDLL("user32", use_last_error=True)
_k32.GetCurrentProcess.restype = wintypes.HANDLE
_u32.GetGuiResources.argtypes = [wintypes.HANDLE, wintypes.DWORD]
_u32.GetGuiResources.restype = wintypes.DWORD


class _PMC(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t)]


_psapi = ctypes.WinDLL("psapi")
_psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE,
                                        ctypes.POINTER(_PMC), wintypes.DWORD]
_psapi.GetProcessMemoryInfo.restype = wintypes.BOOL


def res():
    h = _k32.GetCurrentProcess()
    g = int(_u32.GetGuiResources(h, 0))
    u = int(_u32.GetGuiResources(h, 1))
    pmc = _PMC()
    pmc.cb = ctypes.sizeof(_PMC)
    _psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb)
    return g, u, pmc.WorkingSetSize // (1024 * 1024)


# ---------- 星图墨迹 ----------
from ui.page import CalendarPage as CP                            # noqa: E402

XIUBOX = QRect(CP.XIU_RECT.left(), CP.XIU_RECT.top() - 7,
               CP.XIU_RECT.width(), 49)


def ink(grab=True):
    """返回星图图形区内的深色像素数 + 三通道最小值（判「纯纸面」）。"""
    img = win.page.grab(XIUBOX).toImage()
    img = img.convertToFormat(QImage.Format_ARGB32)
    n = 0
    darkest = 255
    for y in range(img.height()):
        for x in range(img.width()):
            c = img.pixelColor(x, y)
            lum = (c.red() + c.green() + c.blue()) // 3
            if lum < darkest:
                darkest = lum
            if lum < 200:
                n += 1
    return n, darkest


win = MainWindow()
win._scale = 1.0
win._apply_geometry()
win.show()
app.processEvents()
time.sleep(0.4)
app.processEvents()

ck("① 当前页 info 带 xiu 字段",
   bool((win.page.info.get("xiu") or "").strip()),
   "xiu=%r full=%r" % (win.page.info.get("xiu"),
                       win.page.info.get("xiu_full_name")))

# ---------- ① 28 宿轮转 ----------
bad_days = []
zero_cache = []
base = date(2026, 11, 1)
for i in range(28):
    d = base + timedelta(days=i)
    win._set_date(d)
    app.processEvents()
    name = (win.page.info.get("xiu") or "").strip()
    pm = _uit.xiu_pixmap(name, win.page.P["main"], XIUBOX.width(), XIUBOX.height())
    n, dk = ink()
    if pm.isNull() or n == 0:
        bad_days.append((str(d), name, pm.isNull(), n, dk))
    if pm.isNull():
        zero_cache.append(name)
ck("① 连点 28 天：每天都取到非空 pixmap 且画面有墨迹",
   not bad_days, str(bad_days[:6]))

names = set()
for i in range(28):
    win._set_date(base + timedelta(days=i))
    names.add((win.page.info.get("xiu") or "").strip())
ck("① 28 天覆盖 28 个宿名", len(names) == 28, "%d 个" % len(names))

# ---------- ② 长跑 ----------
g0, u0, m0 = res()
first_blank = None
series = []
win._set_date(base)
app.processEvents()
t0 = time.time()
for i in range(1, FRAMES + 1):
    win.page._tick_sheen_force = True
    win.page._sheen_t += 0.02
    if win.page._sheen_t >= 1.0:
        win.page._sheen_t -= 1.0
    win.page.update(win.page.SHEEN_RECT)
    win.page.repaint()
    if i % 250 == 0:
        app.processEvents()
        n, dk = ink()
        g, u, m = res()
        series.append((i, n, dk, g, u, m))
        if n == 0 and first_blank is None:
            first_blank = i
        print("  frame %5d  ink=%4d  darkest=%3d  GDI=%4d  USER=%4d  RSS=%4dMB"
              % (i, n, dk, g, u, m), flush=True)
el = time.time() - t0
g1, u1, m1 = res()

ck("② 长跑期间星图墨迹从未归零", first_blank is None,
   "first_blank_frame=%s, frames=%d" % (first_blank, FRAMES))
ck("② GDI 句柄增长 < 200", (g1 - g0) < 200, "GDI %d → %d" % (g0, g1))
ck("② USER 句柄增长 < 200", (u1 - u0) < 200, "USER %d → %d" % (u0, u1))
ck("② RSS 增长 < 120MB", (m1 - m0) < 120, "RSS %d → %d MB" % (m0, m1))
ck("② 长跑 %d 帧耗时合理" % FRAMES, el < 600, "%.1fs (%.1f 帧/s)" % (el, FRAMES / el))

# ---------- ④ 缓存诊断 ----------
none_src = [p for p, v in _uit._XIU_SRC_CACHE.items() if v is None]
null_pix = [k for k, v in _uit._XIU_PIX_CACHE.items() if v.isNull()]
ck("④ 素材缓存无 None", not none_src, str(none_src[:4]))
ck("④ 成品缓存无 null pixmap", not null_pix, str(null_pix[:4]))
ck("④ 素材索引 28 条", len(_uit._xiu_index()) == 28, "%d" % len(_uit._xiu_index()))

# ---------- ⑤ 素材在长跑后仍可读 ----------
bad_read = []
for nm, path in list(_uit._xiu_index().items())[:6]:
    if not os.path.exists(path):
        bad_read.append((nm, "missing"))
        continue
    im = QImage(path)
    if im.isNull():
        bad_read.append((nm, "null image"))
ck("⑤ 长跑后素材仍存在且可解码", not bad_read, str(bad_read))

# ---------- 报告 ----------
print("\n==== 二十八宿星图 soak ====")
for name, ok, detail in R:
    print("%s %s  :: %s" % ("PASS" if ok else "FAIL", name, detail))
p = sum(1 for _, ok, _ in R if ok)
print("total=%d passed=%d failed=%d" % (len(R), p, len(R) - p))
if p != len(R):
    print("FAILED:", [n for n, ok, _ in R if not ok])

# -*- coding: utf-8 -*-
"""二十八宿星图「久开消失」容错回归（v1.9.28）。

现象（用户 2026-11-08 截图）：软件开启很久之后，「颜色」卡片右侧那一格的**星图变成
空白纸面**，同一格里由 `drawText` 画的宿名（如「虚日鼠」）却还在。

根因（本探针钉住的那条）：素材读取一旦**瞬时失败**（frozen onefile 的 `_MEI` 临时目录
被系统清理 / 杀软短暂锁定 PNG），旧实现把 `None` 与空 QPixmap **写进正缓存**，
于是「一次失败 = 永久空白」—— 文件恢复了也再不会重试。

断言：
  ① 正常：28 宿都能取到非空 pixmap；
  ② 瞬时失败 → 恢复：素材短暂不可读时返回空 pixmap，**恢复后自动复原**（冷却期内不重试）；
  ③ 正缓存只收成功：`_XIU_SRC_CACHE` 无 None、`_XIU_PIX_CACHE` 无空 pixmap；
  ④ 素材索引：目录一时不可读时**不落空缓存**，恢复后能重建出 28 条；
  ⑤ 绘制兜底：pixmap 取不到时 `_paint_xiu` 回退矢量线稿，星图区仍有墨迹（绝不整格留白）；
  ⑥ 通用位图缓存 `_pix_scaled` 同样不缓存失败。
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRect                                  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPixmap                  # noqa: E402
from PySide6.QtWidgets import QApplication                        # noqa: E402

from _box import make_box                                         # noqa: E402

BOX = make_box("_xiures")
SETTINGS = os.path.join(BOX, "settings.json")

app = QApplication.instance() or QApplication([])
from calendar_app import fonts as _fonts                          # noqa: E402
_fonts.install_fonts()

import ui.theme as T                                              # noqa: E402
import ui_main as _uim                                            # noqa: E402
from ui_main import MainWindow                                    # noqa: E402
from ui.page import CalendarPage                                  # noqa: E402

_uim.SETTINGS_PATH = SETTINGS
T.SETTINGS_PATH = SETTINGS

R = []


def ck(name, cond, detail=""):
    R.append((name, bool(cond), detail))


RED = QColor("#c62828")
BOXW, BOXH = CalendarPage.XIU_RECT.width(), 49
XIUBOX = QRect(CalendarPage.XIU_RECT.left(), CalendarPage.XIU_RECT.top() - 7,
               BOXW, 49)


def ink(widget=None):
    """星图图形区内的深色像素数（纸面 ≈ 240+，墨迹 < 200）。"""
    img = (widget or win.page).grab(XIUBOX).toImage().convertToFormat(
        QImage.Format_ARGB32)
    n = 0
    for y in range(img.height()):
        for x in range(img.width()):
            c = img.pixelColor(x, y)
            if (c.red() + c.green() + c.blue()) // 3 < 200:
                n += 1
    return n


# ---------- ① 正常 ----------
idx = T._xiu_index()
ck("① 素材索引 28 条", len(idx) == 28, "%d 条" % len(idx))
bad = [(n, T.xiu_pixmap(n, RED, BOXW, BOXH).isNull()) for n in sorted(idx)]
ck("① 28 宿全部取到非空 pixmap", all(not b for _, b in bad), str(bad[:5]))

# ---------- ② 瞬时失败 → 恢复 ----------
name = "角"
path = idx[name]
T._XIU_SRC_CACHE.pop(path, None)
T._XIU_PIX_CACHE.pop((path, RED.name(), BOXW, BOXH), None)
T._FAIL_AT.pop(path, None)
tmp = path + ".hold"
os.rename(path, tmp)
try:
    pm_bad = T.xiu_pixmap(name, RED, BOXW, BOXH)
    pm_bad2 = T.xiu_pixmap(name, RED, BOXW, BOXH)     # 冷却期内也不应抛异常
finally:
    os.rename(tmp, path)
ck("② 素材不可读时返回空 pixmap（不崩）", pm_bad.isNull() and pm_bad2.isNull())
pm_back = T.xiu_pixmap(name, RED, BOXW, BOXH)         # 冷却期内仍失败
ck("② 冷却期内不反复读盘（仍空）", pm_back.isNull())
time.sleep(T.RETRY_COOLDOWN + 0.15)
pm_ok = T.xiu_pixmap(name, RED, BOXW, BOXH)
ck("② 冷却期后素材恢复 → 自动复原出非空 pixmap", not pm_ok.isNull(),
   "size=%dx%d" % (pm_ok.width(), pm_ok.height()))

# ---------- ③ 正缓存只收成功 ----------
none_src = [p for p, v in T._XIU_SRC_CACHE.items() if v is None or v.isNull()]
null_pix = [k for k, v in T._XIU_PIX_CACHE.items() if v.isNull()]
ck("③ 素材缓存里没有 None / 空图", not none_src, str(none_src[:3]))
ck("③ 成品缓存里没有空 pixmap", not null_pix, str(null_pix[:3]))

# ---------- ④ 索引不落空缓存 ----------
real_dir = T.XIU_DIR
T.XIU_DIR = os.path.join(BOX, "__no_such_dir__")
T._XIU_INDEX = None
T._FAIL_AT.pop("__xiu_index__", None)
empty = T._xiu_index()
ck("④ 目录不可读时返回空索引", empty == {}, str(len(empty)))
ck("④ 空索引没有被钉死（_XIU_INDEX 仍为假值）", not T._XIU_INDEX)
T.XIU_DIR = real_dir
time.sleep(T.RETRY_COOLDOWN + 0.15)
rebuilt = T._xiu_index()
ck("④ 目录恢复后索引可重建 28 条", len(rebuilt) == 28, "%d 条" % len(rebuilt))

# ---------- ⑤ 绘制兜底 ----------
win = MainWindow()
win._scale = 1.0
win._apply_geometry()
win.show()
app.processEvents()
ink_png = ink()
ck("⑤ 正常态：星图区有 PNG 墨迹", ink_png > 100, "ink=%d" % ink_png)

# 把整个素材目录指走 + 清空缓存 ⇒ 模拟「_MEI 被清理、PNG 全不可用」
T.XIU_DIR = os.path.join(BOX, "__gone__")
T._XIU_INDEX = None
T._XIU_SRC_CACHE.clear()
T._XIU_PIX_CACHE.clear()
T._FAIL_AT.clear()
win.page.repaint()
app.processEvents()
ink_fb = ink()
ck("⑤ 素材全失效时回退矢量线稿（星图区仍有墨迹）", ink_fb > 40,
   "ink=%d（PNG 态 %d）" % (ink_fb, ink_png))

T.XIU_DIR = real_dir
T._XIU_INDEX = None
T._FAIL_AT.clear()
win.page.repaint()
app.processEvents()
ink_back = ink()
ck("⑤ 素材恢复后自动换回 PNG", ink_back > 100, "ink=%d" % ink_back)

# ---------- ⑥ 通用位图缓存 ----------
logo = T.IMG_LOGO
tmp2 = logo + ".hold"
T._PIX_CACHE.pop(logo, None)
T._PIX_SCALED_CACHE.pop((logo, 40, 40), None)
T._FAIL_AT.pop(logo, None)
os.rename(logo, tmp2)
try:
    s1 = T._pix_scaled(logo, 40, 40)
finally:
    os.rename(tmp2, logo)
ck("⑥ 位图缺失时返回空 pixmap", s1.isNull())
ck("⑥ 空位图未进正缓存",
   (logo, 40, 40) not in T._PIX_SCALED_CACHE and logo not in T._PIX_CACHE)
time.sleep(T.RETRY_COOLDOWN + 0.15)
s2 = T._pix_scaled(logo, 40, 40)
ck("⑥ 恢复后自动重取", not s2.isNull(), "%dx%d" % (s2.width(), s2.height()))

# ---------- ⑦ v1.9.29：成品缓存改 QImage（QPixmap 是平台资源，会被作废） ----------
# 根因（用户第二次报同一现象）：QPixmap 被平台作废后 isNull() 仍为 False，
# drawPixmap() 静默画 0 笔 —— 缓存握着它 ⇒ 星图空白且回不来。改用 QImage 直绘。
import inspect as _insp                                            # noqa: E402

_xk = list(T._XIU_PIX_CACHE.keys())[:1]
ck("⑦ 成品缓存存的是 QImage（不再是 QPixmap）",
   bool(_xk) and isinstance(T._XIU_PIX_CACHE[_xk[0]], QImage),
   type(T._XIU_PIX_CACHE[_xk[0]]).__name__ if _xk else "空缓存")
ck("⑦ 成品缓存与 _XIU_OUT_CACHE 是同一个字典（旧探针别名仍可用）",
   T._XIU_PIX_CACHE is T._XIU_OUT_CACHE)

_GREEN = QColor("#1f9c3d")
T.xiu_pixmap("角", _GREEN, 77, 49)
_has_pm = [k for k, v in T._XIU_PIX_CACHE.items() if isinstance(v, QPixmap)]
ck("⑦ 成品缓存里没有任何 QPixmap（平台位图一律不驻留）", not _has_pm,
   str(_has_pm[:2]))

# 全透明成品必须被 _has_ink() 挡住：既不返回也不进缓存
_blank = QImage(10, 10, QImage.Format_ARGB32_Premultiplied)
_blank.fill(0)
ck("⑦ _has_ink() 判出全透明成品", T._has_ink(_blank) is False)
_ok_img = T.xiu_image("角", _GREEN, 77, 49)
ck("⑦ _has_ink() 认正常成品", T._has_ink(_ok_img) is True,
   "%dx%d" % (_ok_img.width(), _ok_img.height()))

# 位图缓存整体清理（屏幕 / DPI 变化时窗口会调用）
T._pix_scaled(T.IMG_LOGO, 40, 40)
T._paper_pixmap(64, 64)
ck("⑦ purge 前四类位图缓存都有内容",
   bool(T._PIX_SCALED_CACHE) and bool(T._PAPER_CACHE) and bool(T._XIU_OUT_CACHE))
T.purge_pixmap_caches()
ck("⑦ purge_pixmap_caches() 清空平台位图缓存",
   not T._PIX_CACHE and not T._PIX_SCALED_CACHE and not T._PAPER_CACHE
   and not T._XIU_OUT_CACHE)
ck("⑦ purge 不动素材 QImage 与索引（不必重读盘）",
   bool(T._XIU_SRC_CACHE) and bool(T._XIU_INDEX))
_src_ce = _insp.getsource(MainWindow.changeEvent)
ck("⑦ 窗口挂上了屏幕 / DPI 变化的兜底重建",
   "ScreenChangeInternal" in _src_ce and "purge_pixmap_caches" in _src_ce)

# ---------- 报告 ----------
print("\n==== 二十八宿星图容错 ====")
for nm, ok, detail in R:
    print("%s %s  :: %s" % ("PASS" if ok else "FAIL", nm, detail))
p = sum(1 for _, ok, _ in R if ok)
print("total=%d passed=%d failed=%d" % (len(R), p, len(R) - p))
if p != len(R):
    print("FAILED:", [n for n, ok, _ in R if not ok])

# -*- coding: utf-8 -*-
"""印刷主题层：素材路径 / 调色板 / 字体族 / 位图缓存（ui 包公共底座）。"""
import os
import sys
import time

from PySide6.QtCore import Qt, QRect, QRectF
from PySide6.QtGui import (QBitmap, QColor, QFont, QImage, QLinearGradient,
                           QPainter, QPen, QPixmap, QRegion)

from calendar_app import fonts as calendar_app_fonts


if getattr(sys, "frozen", False):
    _BASE = os.path.dirname(os.path.abspath(sys.executable))
else:
    _BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # ui/ 的上一级 = 工程根

SETTINGS_PATH = os.path.join(_BASE, "settings.json")


def settings_path():
    """可写配置路径（v1.9.4）。

    frozen 时优先 exe 同目录；若该目录只读（如 Program Files / 网络盘）
    或尚未生成且不可写，回退到 %APPDATA%/农历日历/settings.json，
    避免「八字等配置无法保存」的静默失败。
    """
    p = SETTINGS_PATH
    if getattr(sys, "frozen", False):
        if os.path.exists(p):
            return p
        if os.access(os.path.dirname(p) or ".", os.W_OK):
            return p
        appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(appdata, "农历日历", "settings.json")
    return p

# ---- 素材根目录（v1.9.26：全部图片素材集中到 assets/，便于上传 GitHub）----
# frozen：随包附带于 _MEIPASS/assets；源码：工程根/assets
if getattr(sys, "frozen", False):
    _ROOT_DIR = getattr(sys, "_MEIPASS",
                        os.path.dirname(os.path.abspath(sys.executable)))
else:
    _ROOT_DIR = _BASE
_ASSETS = os.path.join(_ROOT_DIR, "assets")

# 祭拜三清素材（祖师爷 / 香炉）
_ASSET_DIR = os.path.join(_ASSETS, "祖师爷")
# 生肖剪影素材
_ZODIAC_DIR = os.path.join(_ASSETS, "生肖")
IMG_ZUSHIYE = os.path.join(_ASSET_DIR, "祖师爷.png")
IMG_XIANGLU = os.path.join(_ASSET_DIR, "香炉.png")

# 八卦图素材
IMG_BAGUA = os.path.join(_ASSETS, "八卦.png")
# 应用图标（logo.png：用于窗口 / 托盘 / exe 图标）
IMG_LOGO = os.path.join(_ASSETS, "logo.png")
# 龙 / 凤 / 云纹剪纸素材（随主题红绿切换）
_LF_DIR = os.path.join(_ASSETS, "龙凤")
# 二十八宿星图素材（v1.9.24：用户提供的 300×300 古刻本 PNG —— 星点 + 连线 + 宿字 + 日文假名）
XIU_DIR = os.path.join(_ASSETS, "二十八星宿")
# 联系作者图标（白底透明，运行时着色为墨色）
_ICON_DIR = os.path.join(_ASSETS, "图标")
IMG_ICON_GITHUB = os.path.join(_ICON_DIR, "github.png")
IMG_ICON_BILIBILI = os.path.join(_ICON_DIR, "bilibili.png")
IMG_ICON_WEIBO = os.path.join(_ICON_DIR, "weibo.png")


def _tone_of(main) -> str:
    """按当日主题主色取「红 / 绿」：法定假日为红，平日为绿。"""
    return "红" if main.red() >= main.green() else "绿"


def _lf_asset(name: str, tone: str) -> str:
    """龙凤 / 云纹素材路径：<龙凤>/<name>（红|绿）.png"""
    return os.path.join(_LF_DIR, "%s（%s）.png" % (name, tone))

# ---- 纸色（节日主题只切换印刷色） ----
PAPER = QColor("#faf8f0")
PAPER_EDGE = QColor("#e6e2d4")
INK = QColor("#5a5a50")

# 颜色示意（取各色系代表色做小圆点）
COLOR_CHIPS = {"黑": "#2b2b2b", "蓝": "#3a5fa0", "灰": "#9a9a9a", "青": "#2e9d8b",
               "绿": "#2e8b57", "红": "#c0392b", "紫": "#7d3c98", "黄": "#c9a227",
               "棕": "#8d6e63", "白": "#f5f5f0", "金": "#d4af37", "银": "#b8c0c8"}


def _font(size, families, weight=QFont.Normal, italic=False):
    """构造 QFont。

    ⚠ 内置 Noto 系字体**没有斜体面**：一旦 `setItalic(True)`，Qt 会走合成斜体
    分支，该分支**完全忽略字重轴** —— 实测 Normal / Bold / Black 全部退化成
    同一个字形（深墨像素一律 587，甚至比 Regular 的 719 更细），页头英文
    因此「只是变大、不会加粗」。故此处**拒绝 italic**：需要斜体的地方改用
    `_painter_shear()` 施加仿射切变，既保留真实字重又得到斜体观感。
    """
    f = QFont()
    f.setFamilies(families)
    f.setPixelSize(size)
    f.setWeight(weight)
    if italic:
        f.setItalic(True)      # 仅对「非内置族」兜底；内置族请改走 _painter_shear
    return f


# 合成斜体的切变量（约 14°，与常见 italic 观感接近）
SHEAR = -0.25


def _painter_shear(p, center_x):
    """在画笔上施加相对 center_x 的水平切变，模拟斜体（保留真实字重）。

    与 `QFont.setItalic(True)` 的区别：后者在内置字体缺斜体面时会触发
    Qt 的合成斜体分支，把字重轴一并吞掉；切变只做几何变换，字形仍由
    选定字重的轮廓直接光栅化，故 Bold / Black 依然是 Bold / Black。
    调用方需自行 `p.save()` / `p.restore()` 包裹。
    """
    p.translate(center_x, 0.0)
    p.shear(SHEAR, 0.0)
    p.translate(-center_x, 0.0)


def _tinted_pixmap(path, color, size):
    """把白色透明图标重新着色（保留原有 alpha），用于浅色「关于」对话框。"""
    pm = QPixmap(path)
    if pm.isNull():
        return QPixmap()
    pm = pm.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    img = pm.toImage().convertToFormat(QImage.Format_ARGB32)
    for y in range(img.height()):
        for x in range(img.width()):
            a = img.pixelColor(x, y).alpha()
            if a:
                c = QColor(color)
                c.setAlpha(a)
                img.setPixelColor(x, y, c)
    return QPixmap.fromImage(img)


def _mail_pixmap(color, size):
    """绘制信封图标（用于「邮箱」联系行）。"""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(color), 1.6))
    p.setBrush(Qt.NoBrush)
    r = QRectF(2.0, 5.0, size - 4.0, size - 10.0)
    p.drawRoundedRect(r, 2.0, 2.0)
    p.drawLine(r.left() + 2.0, r.top() + 1.6, size / 2.0, size * 0.58)
    p.drawLine(r.right() - 2.0, r.top() + 1.6, size / 2.0, size * 0.58)
    p.end()
    return pm


# ---------- 素材 / 底纹缓存 ----------
# 卡顿主因：绘制过程中直接 QPixmap(路径) 会在**每一帧**重新读盘 + 解码 + 平滑缩放
# （实测龙凤 4.5ms/帧、八卦 1.4ms/帧，整页 57ms/帧 ≈ 17fps，拖动窗口明显发滞）。
# 素材属于静态资源，按「路径」与「路径+目标尺寸」缓存即可。
_PIX_CACHE = {}
_PIX_SCALED_CACHE = {}
_PAPER_CACHE = {}

# ---- 「读不到」不得变成永久判决（v1.9.28）----
# 现象：软件久开之后「颜色」卡右侧的二十八宿星图**永久性变空白**（宿名文字仍在）。
# 根因：素材读取一旦瞬时失败（frozen 下 onefile 的 _MEI 临时目录被系统/杀软清理、
#   或文件被占用锁住），旧实现把 `None` / 空 QPixmap **写进正缓存**，此后每次绘制都
#   直接命中这个「失败结论」—— 文件恢复了也再也不重试，于是星图再也回不来。
# 处置：失败只记「发生时刻」，按 RETRY_COOLDOWN 冷却重试；**正缓存只收成功产物**。
#   ⇒ 素材一旦可读，画面当帧（最多冷却期后）自行复原。
RETRY_COOLDOWN = 1.5          # 秒：失败后多久允许重试一次
_FAIL_AT = {}                 # 资源键 -> 上次失败时刻（time.monotonic）


def _failed_recently(key):
    return (time.monotonic() - _FAIL_AT.get(key, -1e9)) < RETRY_COOLDOWN


def _mark_failed(key):
    _FAIL_AT[key] = time.monotonic()


def _mark_ok(key):
    _FAIL_AT.pop(key, None)


def _pix_cached(path):
    """按路径缓存的原始 QPixmap（读不到时不缓存，冷却后自动重试）。"""
    pm = _PIX_CACHE.get(path)
    if pm is not None and not pm.isNull():
        return pm
    if _failed_recently(path):
        return QPixmap()
    pm = QPixmap(path) if os.path.exists(path) else QPixmap()
    if pm.isNull():
        _PIX_CACHE.pop(path, None)
        _mark_failed(path)
        return QPixmap()
    _mark_ok(path)
    _PIX_CACHE[path] = pm
    return pm


def _pix_scaled(path, w, h):
    """按 (路径, 宽, 高) 缓存的预缩放 QPixmap（每帧省去一次平滑缩放）。"""
    key = (path, w, h)
    pm = _PIX_SCALED_CACHE.get(key)
    if pm is not None and not pm.isNull():
        return pm
    src = _pix_cached(path)
    if src.isNull():
        _PIX_SCALED_CACHE.pop(key, None)      # 失败不进正缓存
        return QPixmap()
    pm = src.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    if pm.isNull():
        return QPixmap()
    _PIX_SCALED_CACHE[key] = pm
    return pm


# ---------- 二十八宿星图素材（v1.9.24，用户提供的古刻本 PNG） ----------
# 素材为 300×300 透明底黑墨线稿，每张自带「宿字 + 日文假名」，故**必须裁到墨迹包围盒**
# 再等比缩放 —— 原图墨迹在画布里的占比与位置每宿都不同（角宿只占 128×135、奎宿占
# 250×289），直接按画布缩放会让 28 天里星图大小参差不齐。
# ⚠ 裁切阈值用 `createAlphaMask()`（alpha ≥ 128）：实测按 alpha > 8 会把纸面**淡纹理噪点**
#   一并算进包围盒（角宿 128×135 → 误成 225×224、参宿顶部多出 21 行），出图必然大小不稳。
# ⚠ 着色走 `QPainter.CompositionMode_SourceIn`（C++ 一次性替换 RGB、保留原 alpha），
#   比 `_tinted_pixmap()` 的逐像素 Python 循环快两个数量级（后者 300×300 要 ~60ms/张）。
_XIU_SRC_CACHE = {}      # 路径 -> 已裁到墨迹的 QImage（失败为 None）
# ⚠ v1.9.29：这里**存的是 QImage，不再是 QPixmap**。
# 现象（用户第二次报同一个 bug）：星图格子只剩「角木蛟」三字，图整块空白，
#   且**回不来**。v1.9.28 已保证「读不到不写正缓存」，所以失败链早被切断；
#   剩下的唯一通路是「正缓存里那个 QPixmap 变成了画不出东西的僵尸」。
# 为什么 QPixmap 会僵尸：它是**平台侧资源**（Windows 上是 DIB + 平台 surface）。
#   显示器休眠 / 分辨率与 DPI 变化 / 远程桌面重连 / 会话切换都会让平台把已分配的
#   pixmap surface 作废，而 `QPixmap.isNull()` 只看宽高 —— 仍是 False，
#   `drawPixmap()` 则静默画 0 笔。缓存握着它 ⇒ 空白一直持续到重启软件。
#   同页的龙凤 / 纸纹也是 pixmap，但它们是**每帧从 `_PIX_CACHE` 取的同一 QPixmap**，
#   用户没报它们消失，说明该机器上作废是**偶发**的（命中哪个算哪个）。
# 处置：成品缓存改为 QImage（纯 CPU 内存，不存在「被平台作废」这回事），
#   绘制端改用 `drawImage()` —— 光栅引擎下与 `drawPixmap()` 同为一次位块传送，
#   帧成本不变，但彻底移除了这条失败通路。
_XIU_OUT_CACHE = {}      # (路径, 颜色, 宽, 高) -> 着色 + 缩放后的成品 QImage
_XIU_PIX_CACHE = _XIU_OUT_CACHE   # 兼容别名（v1.9.28 及更早的探针按旧名取用）
_XIU_INDEX = None        # 宿名 -> 素材路径


def _xiu_index():
    """扫描素材目录，建立「宿名 → 文件路径」索引。

    文件名形如 ``01 · 角宿-角木蛟.png`` —— 取「·」之后的首字（角 / 亢 / 氐 …）作键，
    与 `calendar_app.xiu28.XIU28` 的宿名一一对应；目录缺失时返回空字典（绘制端自动跳过）。

    ⚠ v1.9.28：**空结果不落缓存**（旧实现把 ``{}`` 永久钉在 ``_XIU_INDEX`` 上 ——
      只要第一次扫描恰逢素材目录还没就绪 / 临时被清，整辈子都拿不到星图）。
    """
    global _XIU_INDEX
    if _XIU_INDEX:
        return _XIU_INDEX
    if _failed_recently("__xiu_index__"):
        return _XIU_INDEX or {}
    idx = {}
    try:
        for fn in os.listdir(XIU_DIR):
            if not fn.lower().endswith(".png"):
                continue
            head = fn.split("·", 1)[-1].strip()
            if head:
                idx.setdefault(head[0], os.path.join(XIU_DIR, fn))
    except OSError:
        idx = {}
    if idx:
        _mark_ok("__xiu_index__")
        _XIU_INDEX = idx
    else:
        _mark_failed("__xiu_index__")
    return idx


def _xiu_source(path):
    """加载星图素材并裁到墨迹包围盒（透明边全部去掉），按路径缓存。

    ⚠ v1.9.28：**读不到（或解码失败）不写正缓存**，只记失败时刻 —— 这是「久开之后
      星图永久消失」的根治点：瞬时失败不再变成永久结论。
    """
    if path in _XIU_SRC_CACHE:
        return _XIU_SRC_CACHE[path]
    if _failed_recently(path):
        return None
    img = None
    if path and os.path.exists(path):
        raw = QImage(path)
        if not raw.isNull():
            img = raw.convertToFormat(QImage.Format_ARGB32)
            bb = QRegion(QBitmap.fromImage(img.createAlphaMask())).boundingRect()
            if bb.width() > 0 and bb.height() > 0:
                img = img.copy(bb)
    if img is None or img.isNull():
        _mark_failed(path)
        return None
    _mark_ok(path)
    _XIU_SRC_CACHE[path] = img
    return img


def _has_ink(img):
    """QImage 里是否有任何不透明像素（用 alpha 掩码包围盒判断，C++ 侧一次完成）。

    与 `_xiu_source` 同一套阈值口径：`createAlphaMask()` 以 alpha ≥ 128 为准。
    v1.9.29 用它把「色彩化链路静默产出全透明成品」挡在正缓存之外 ——
    这种成品 `isNull()` 为 False、`drawImage()` 一笔不画，正是「空白且回不来」
    的另一条通路（`QPainter(out)` 未能 begin 时就是这个结果）。
    """
    if img is None or img.isNull():
        return False
    mask = img.createAlphaMask()
    if mask.isNull():
        return False
    bb = QRegion(QBitmap.fromImage(mask)).boundingRect()
    return bb.width() > 0 and bb.height() > 0


def xiu_image(name, color, box_w, box_h):
    """宿名 → 按主题色着色、等比缩放进 ``box_w`` × ``box_h`` 的成品 QImage。

    三级缓存：素材（按路径）→ 成品（按 路径 / 颜色 / 尺寸）。`paintEvent` 每帧调用，
    命中缓存后只是取一次字典，不得在绘制期读盘或缩放。

    ⚠ v1.9.28：**失败绝不进正缓存**（旧实现把一次失败钉成永久空白）；
      缓存里若翻出空图，按 miss 处理并重建。
    ⚠ v1.9.29：成品缓存**只收 QImage**（见 `_XIU_OUT_CACHE` 上方的成因说明），
      且入缓存前过 `_has_ink()` —— 全透明成品既不返回也不缓存，调用方走矢量兜底。
    """
    path = _xiu_index().get(name)
    key = (path, QColor(color).name(), int(box_w), int(box_h))
    img = _XIU_OUT_CACHE.get(key)
    if img is not None and not img.isNull():
        return img
    _XIU_OUT_CACHE.pop(key, None)
    src = _xiu_source(path) if path else None
    if src is None or src.isNull():
        return QImage()                  # 失败：不缓存，下帧再看
    sc = min(box_w / float(src.width()), box_h / float(src.height()))
    w = max(1, int(round(src.width() * sc)))
    h = max(1, int(round(src.height() * sc)))
    small = src.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    out = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
    out.fill(Qt.transparent)
    q = QPainter(out)
    if not q.isActive():                 # 画布没起来：不产出「假成品」
        return QImage()
    q.drawImage(0, 0, small)
    q.setCompositionMode(QPainter.CompositionMode_SourceIn)
    q.fillRect(QRect(0, 0, w, h), QColor(color))
    q.end()
    if not _has_ink(out):
        _mark_failed(key)
        return QImage()
    _XIU_OUT_CACHE[key] = out
    return out


def xiu_pixmap(name, color, box_w, box_h):
    """``xiu_image()`` 的 QPixmap 版本（兼容v1.9.28 及更早的调用点 / 探针）。

    ⚠ 返回的是**每次现造**的 QPixmap，**不缓存** —— 缓存 QPixmap 正是 v1.9.29
      修掉的那个「久开之后空白且回不来」的坑。绘制端应优先用 `xiu_image()`
      + `drawImage()`。
    """
    img = xiu_image(name, color, box_w, box_h)
    if img.isNull():
        return QPixmap()
    return QPixmap.fromImage(img)


def purge_pixmap_caches():
    """清空全部平台位图缓存（屏幕 / DPI 变化时由窗口调用）。

    屏幕切换、DPI 变更、远程桌面重连、显示器休眠唤醒之后，已分配的 QPixmap
    可能被平台作废：`isNull()` 仍为 False，但一画就是空的。这类作废**无法在
    Python 侧探测**，只能在事件到达时把缓存整体丢掉、下一帧重建 ——
    重建成本是每张一次读盘 + 一次平滑缩放，只发生在分辨率变化的瞬间。
    """
    _PIX_CACHE.clear()
    _PIX_SCALED_CACHE.clear()
    _PAPER_CACHE.clear()
    _XIU_OUT_CACHE.clear()
    # 素材（QImage）与索引（纯路径）不依赖平台 surface，保留即可，避免整体重读盘。


def _paper_pixmap(w, h):
    """缓存纸面底纹（纸色 + 顶部微光渐变），避免每帧重算全屏渐变。"""
    pm = _PAPER_CACHE.get((w, h))
    if pm is None:
        pm = QPixmap(w, h)
        pm.fill(PAPER)
        q = QPainter(pm)
        g = QLinearGradient(0, 0, 0, h)
        g.setColorAt(0, QColor(255, 255, 255, 40))
        g.setColorAt(1, QColor(120, 110, 80, 18))
        q.fillRect(QRect(0, 0, w, h), g)
        q.end()
        _PAPER_CACHE[(w, h)] = pm
    return pm


# 字体族：内置字体（随 exe 发布的 Noto Serif/Sans SC 子集）优先，系统字体仅作兜底。
# 这样在任何 Windows 设备上字形完全一致，不会出现「换台机器字就变了」。
# 内置族不能在这里直接拼进列表 —— 注册字体必须在 QApplication 之后，
# 而 ui_main 常在任何 QApplication 之前就被 import；改由 use_builtin_fonts()
# 在创建控件时把内置族插到各列表最前（幂等）。
ZH_FONT = ["STZhongsong", "华文中宋", "SimSun", "NSimSun", "Microsoft YaHei"]
ZH_SONG = ["SimSun", "NSimSun", "宋体"]        # 正文统一宋体（原楷体/仿宋观感）
# 箴谶正文：无内置楷体，统一走内置宋体（字形一致优先于书体差异）
ZH_WISDOM = ["KaiTi", "楷体", "STKaiti", "STXingkai", "华文行楷", "SimSun"]
NUM_FONT = ["Rockwell", "Georgia", "Arial Black", "Arial"]
EN_FONT = ["Georgia", "Times New Roman", "Arial"]
_SERIF_LISTS = (ZH_FONT, ZH_SONG, ZH_WISDOM, NUM_FONT, EN_FONT)
_FONT_BUILTIN_DONE = False


def use_builtin_fonts():
    """把内置字体族插到上述字体列表最前（幂等；未注册则保持系统字体兜底）。"""
    global _FONT_BUILTIN_DONE
    if _FONT_BUILTIN_DONE:
        return True
    serif = calendar_app_fonts.SERIF_FAMILY
    if serif not in calendar_app_fonts.install_fonts():
        return False
    for lst in _SERIF_LISTS:
        if serif not in lst:
            lst.insert(0, serif)
    _FONT_BUILTIN_DONE = True
    return True


def palette_for(info: dict) -> dict:
    """按「法定假日 / 双休日（调休上班除外）」返回印刷配色（绿色 / 红色主题）。

    v1.9.17：双休日（周六 / 周日）也走红色（用户反馈「现在只有国定假日变成红色，
    双休日没有变红，让双休日也改为红色」）。`weekend` 由 `engine.get_day_info`
    依 `date.weekday()` 写入，与 `holiday` 分开——后者还要驱动「法定假日 · xx」文案。

    v1.9.18：**调休上班日**（周末被国务院调为工作日）走**绿色**（用户反馈
    「今天按照国内是调休，虽然是周末但是是上班的，所以这个需要调整」）。
    """
    if (info.get("holiday") or info.get("weekend")) and not info.get("workday"):
        return {"main": QColor("#c62828"), "dark": QColor("#8e1a1a"),
                "pale": QColor("#f0b9b9"), "stamp_bg": QColor("#fceaea"),
                "box_bg": QColor("#f8efeb")}
    return {"main": QColor("#1f9c3d"), "dark": QColor("#136b29"),
            "pale": QColor("#8fcf9f"), "stamp_bg": QColor("#eaf6ec"),
            "box_bg": QColor("#f2efdf")}

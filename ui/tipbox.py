# -*- coding: utf-8 -*-
"""悬停提示（自绘，替代 QToolTip）。

**为什么不用 QToolTip**（v1.9.31，用户反馈「悬停出现的内容消失得特别快」）：
`QToolTip.showText()` 弹出的 `QTipLabel` 是 Qt 自己管理的顶层窗口，实测**显示后
约 0.7 秒会自行收起**，期间 `QToolTip.hideText()` 的调用计数为 0 —— 也就是**不是**
我们的代码收的，而是 Qt 内部收的。用户手没动、光标还停在方块上，内容就没了。

改为自己持有一个 `QLabel`：

- 窗口标志 `Qt.ToolTip | Qt.FramelessWindowHint`（无边框、置顶、不进任务栏）；
- `WA_ShowWithoutActivating`（不抢焦点）+ `WA_TransparentForMouseEvents`（鼠标穿透，
  点到提示上等于点到下面的页面 ⇒ 不会因为「光标压到提示」而触发页面 Leave）；
- 显示 / 隐藏**完全由页面的悬停状态驱动**：光标停在命中区内就一直显示，
  移出命中区、切换命中项、页面被隐藏时才收 —— 不再有任何超时自动消失。
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QFont
from PySide6.QtWidgets import QLabel


def _css_color(c):
    """把 QColor / 字符串统一成 CSS 颜色文本。

    ⚠ 面板主题里的 `box_bg` / `dark` / `main` 是 **QColor 对象**；直接 `"%s" % c`
    会得到 `PySide6.QtGui.QColor.fromRgbF(0.949, ...)` —— 这不是合法 CSS，
    整条规则会被 Qt 丢掉（v1.9.31 踩过：提示窗**只画文字、背景透明**）。
    """
    return c.name() if hasattr(c, "name") else str(c)


def _css_families(css):
    """`"'Noto Sans SC', 'Microsoft YaHei', sans-serif"` → `['Noto Sans SC', 'Microsoft YaHei']`。

    给 `QFont.setFamilies()` 用（排除 CSS 的通用族名，Qt 不认 `sans-serif`）。
    """
    out = []
    for part in (css or "").split(","):
        name = part.strip().strip("'\"")
        if name and name.lower() not in ("sans-serif", "serif", "monospace",
                                         "cursive", "fantasy", "system-ui"):
            out.append(name)
    return out


class TipBox(QLabel):
    """轻量提示框：多行文本 + 自动折行 + 贴光标显示且不遮光标。"""

    MAX_TEXT_W = 330        # 正文最大宽度（超出自动折行）
    GAP = 14                # 与光标的间距
    PAD_X = 10              # 左右内边距（由样式表 padding 实现，这里只用于算宽）
    PAD_Y = 7
    FONT_PX = 13            # 正文字号（逻辑像素）

    def __init__(self):
        super().__init__(None, Qt.ToolTip | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.setTextFormat(Qt.PlainText)
        self._text = ""

    # ---------- 内容 / 配色 ----------
    def text_now(self):
        return self._text

    def show_text(self, text, anchor, box_bg, dark, main, font_css):
        """在 anchor（全局坐标）右侧偏下显示；靠边时自动翻到左 / 上，永不遮光标。"""
        text = text or ""
        if not text:
            self.hide_tip()
            return
        # ⚠⚠ v1.9.33：字体**必须先显式设进控件**，再量尺寸 —— 不能只写在样式表里。
        # 样式表的 `font-size` 要等控件被 polish 之后才反映到 `fontMetrics()`，
        # 而 `_relayout()` 是在 `setStyleSheet()` 之后**立刻**量的：拿到的是默认字号
        # 的 `lineSpacing()`（13px 真值 19，默认只有 17），于是高度按 17 算、文字按 19
        # 排 —— 每行短 2px，第 2 行起就被下边缘裁掉（v1.9.32 用户报「字体没有显示完整」，
        # 截图上第二行只剩上半截）。DPI 缩放越大、偏差越明显。
        font = QFont()
        font.setFamilies(_css_families(font_css) or ["sans-serif"])
        font.setPixelSize(self.FONT_PX)
        self.setFont(font)
        # 样式表只留配色 / 圆角 / 内边距，**不再写 font-size / font-family**，
        # 避免两处字体来源打架。
        self.setStyleSheet(
            "QLabel{background:%s;color:%s;border:1px solid %s;"
            "border-radius:5px;padding:%dpx %dpx;}"
            % (_css_color(box_bg), _css_color(dark), _css_color(main),
               self.PAD_Y, self.PAD_X))
        if text != self._text:
            self._text = text
            self.setText(text)
        self._relayout(anchor)

    def _wrapped_lines(self, fm, text_w):
        """按 text_w 手动折行后统计「显示行数」（折行由 QLabel 做，这里只算高度）。"""
        n = 0
        for line in self._text.split("\n"):
            if not line:
                n += 1
                continue
            cur = ""
            for ch in line:
                if cur and fm.horizontalAdvance(cur + ch) > text_w:
                    n += 1
                    cur = ch
                else:
                    cur += ch
            n += 1
        return max(1, n)

    def _relayout(self, anchor):
        """按内容算宽高（受 MAX_TEXT_W 约束）并贴边摆放。

        ⚠ 高度**自己算**，不用 `QLabel.heightForWidth()`：实测它对「纯文本 +
        wordWrap」返回偏小的值（4 行只给 60px，而 lineSpacing 已是 15px ⇒ 第 4 行
        被裁）。按「折行行数 × lineSpacing + 上下内边距 + 边框」算最稳。
        """
        fm = self.fontMetrics()
        widest = 0
        for line in self._text.split("\n"):
            widest = max(widest, fm.horizontalAdvance(line))
        # 宽 = 最长行 + 左右内边距 + 边框（2）+ **6px 余量**。
        # ⚠ 余量不能省：QLabel 自己的折行宽度判定与 `horizontalAdvance()` 有细微差别，
        # 只留 2px 时高 DPI 下会把「刚好放得下」的那行再折一次 —— 多出一行、被下边缘裁掉
        # （实测 DPR=2.0 的「值神：黑道 天刑 · 建除开日」正好卡在这个边界）。
        w = min(widest + self.PAD_X * 2 + 8, self.MAX_TEXT_W)
        w = max(w, 80)
        self.setFixedWidth(w)
        lines = self._wrapped_lines(fm, w - self.PAD_X * 2 - 2)
        # 高度 = 行数 × lineSpacing + 上下内边距（14）+ 上下边框（2）+ 4px 余量。
        # 字体已由 `show_text()` 显式设进控件，这里的 `fontMetrics()` 就是渲染时
        # 真正用的那把字体 —— **不要改回「靠样式表 font-size 量高度」**（见 show_text）。
        # 余量给 4px 是给高 DPI 留的：实测 DPR=2.0 时 Qt 的文本行与内边距的取整方向
        # 不一致，余量 2px 只剩 1px 富余，4px 则稳定在 ~4px，任何缩放都不裁。
        h = lines * fm.lineSpacing() + self.PAD_Y * 2 + 2 + 4
        self.setFixedHeight(h)
        scr = QGuiApplication.screenAt(anchor) or QGuiApplication.primaryScreen()
        geo = scr.availableGeometry()
        x = anchor.x() + self.GAP
        y = anchor.y() + self.GAP
        if x + w > geo.right():                    # 右边放不下 → 翻到光标左侧
            x = anchor.x() - self.GAP - w
        if y + h > geo.bottom():                   # 下边放不下 → 翻到光标上方
            y = anchor.y() - self.GAP - h
        x = max(geo.left(), min(x, geo.right() - w))
        y = max(geo.top(), min(y, geo.bottom() - h))
        self.move(x, y)
        if not self.isVisible():
            self.show()
        self.raise_()

    def hide_tip(self):
        """收起提示。⚠ 允许在「C++ 对象已被销毁」之后被调用（程序退出时 Qt 会先
        销毁无父的顶层窗口，随后页面才收到 hideEvent，此时 Python 包装器已失效）。"""
        self._text = ""
        try:
            if self.isVisible():
                self.hide()
        except RuntimeError:
            pass

# -*- coding: utf-8 -*-
"""肆月日历 - 农历 / 宜忌 / 运势引擎。

数据参考：钦天监（正式版）两广·港澳通书（宋韶光 / 永经堂 / 广经堂 宽松口径），
以「建除十二神 + 黄道黑道值神」为正文主干，神煞作加减修正。
底层历法计算使用 lunar-python。
"""

from __future__ import annotations

import math
from datetime import date

from lunar_python import Solar

from calendar_app.daojiao import dao_festivals
from calendar_app.gua import daily_gua
from calendar_app.holidays import (BUILTIN_YEARS, get_holiday,  # noqa: F401
                                   is_makeup_workday)

# --------------------------------------------------------------------------
# 一、建除十二神 → 宜 / 忌（通胜正文主干，引自钦天监通书数据）
# --------------------------------------------------------------------------

ZHIXING_YIJI = {
    "建": (["出行", "赴任", "见贵", "求财", "祈福", "祭祀", "会亲友", "签约", "进人口"],
           ["动土", "开仓", "掘井", "安葬", "诉讼"]),
    "除": (["祭祀", "祈福", "求医", "治病", "扫舍", "解除", "出行", "上任", "疗病"],
           ["嫁娶", "开市", "安葬", "搬床", "栽种"]),
    "满": (["开市", "立券", "交易", "纳财", "祭祀", "祈福", "进人口", "安床", "收纳"],
           ["服药", "栽种", "安葬", "出行", "求医"]),
    "平": (["修饰垣墙", "平治道涂", "嫁娶", "订婚", "纳采", "会亲友",
            "求医", "治病", "解除", "安床", "走访"],
           ["开渠放水", "栽种", "掘井", "行丧", "争讼"]),
    "定": (["祭祀", "祈福", "订婚", "纳采", "嫁娶", "安床", "入学", "定盟",
            "立券", "交易", "纳财", "修造", "动土", "开市", "开业", "扫舍", "清理"],
           ["诉讼", "出行", "交涉", "搬迁", "移徙", "入宅", "乔迁"]),
    "执": (["捕捉", "造屋", "收敛", "纳财", "签约", "立券", "搬迁"],
           ["开市", "出行", "安葬", "动土", "求医", "治病", "探病", "就医"]),
    "破": (["破屋坏垣", "拆卸", "求医", "治病", "解除"],
           ["嫁娶", "开市", "动土", "安葬", "签约", "出行", "求财"]),
    "危": (["安床", "祭祀", "祈福", "会亲友", "出行", "安葬"],
           ["登高", "行船", "搬迁", "开业", "栽种", "嫁娶"]),
    "成": (["开市", "入学", "结婚", "立券", "交易", "纳财", "动土", "修造",
            "安床", "出行", "赴任", "求医", "签约", "会亲友"],
           ["诉讼", "争执", "拆卸"]),
    "收": (["纳财", "进人口", "收账", "讨债", "催款", "栽种", "捕捉",
            "立券", "入学", "讨要旧欠"],
           ["出行", "安葬", "搬迁", "开市", "放水"]),
    "开": (["开市", "动土", "安床", "求医", "入学", "祭祀", "祈福", "会亲友",
            "出行", "乔迁", "搬迁", "签约"],
           ["安葬", "放水", "哭泣", "安床收账"]),
    "闭": (["筑堤", "安葬", "修补", "收纳", "立券", "收敛", "整理", "扫舍",
            "订婚", "纳采", "嫁娶", "交易", "修造"],
           ["开市", "开业", "出行", "远行", "手术", "上任", "开光", "就医",
            "入宅", "移徙", "搬迁", "乔迁", "求人", "见贵", "求官", "求职"]),
}

# --------------------------------------------------------------------------
# 二、黄道 / 黑道值神 → 宜 / 忌
# --------------------------------------------------------------------------

TIANSHEN_YIJI = {
    "青龙": (["嫁娶", "开市", "出行", "会亲友", "动土", "纳财", "立券", "交易",
              "求职", "见贵", "签约", "搬迁"], []),
    "明堂": (["会亲友", "谈判", "签约", "立券", "文书", "见贵", "求职", "出行",
              "商务洽谈"], []),
    "金匮": (["纳财", "开市", "立券", "交易", "收藏", "提现", "收账", "催款",
              "储蓄"], []),
    "天德": (["祈福", "祭祀", "行善", "嫁娶", "会亲友", "求职", "见贵", "和解"], []),
    "玉堂": (["入学", "考试", "上书", "求职", "见贵", "文案", "会亲友", "面试"], []),
    "司命": (["安床", "修造", "祭祀", "入宅", "乔迁", "立券", "交易", "合作",
              "求职", "搬迁", "见贵"], []),
    "天刑": ([], ["诉讼", "争执", "斗殴", "求财"]),
    "朱雀": ([], ["争吵", "签约", "远行", "口舌"]),
    "白虎": ([], ["手术", "丧葬", "冒险", "见血", "出行"]),
    "天牢": ([], ["出行", "求财", "诉讼", "搬迁"]),
    "玄武": ([], ["夜行", "交易", "泄密", "签约"]),
    "勾陈": ([], ["动土", "搬迁", "诉讼", "追讨", "投资", "合伙", "理财"]),
}

HUANG_DAO_SHEN = {"青龙", "明堂", "金匮", "天德", "玉堂", "司命"}

# 建除十二神性质分值（用于整体运势打分）
ZHIXING_SCORE = {"建": 6, "除": 5, "满": 6, "平": 4, "定": 7, "执": 5,
                 "成": 8, "收": 6, "开": 8, "闭": -2, "破": -10, "危": -4}

# --------------------------------------------------------------------------
# 三、生肖关系（合冲派：日支 ↔ 生肖支）
# --------------------------------------------------------------------------

LIU_HE = {"子": "丑", "丑": "子", "寅": "亥", "亥": "寅", "卯": "戌", "戌": "卯",
          "辰": "酉", "酉": "辰", "巳": "申", "申": "巳", "午": "未", "未": "午"}

SAN_HE_GROUPS = [("申", "子", "辰"), ("亥", "卯", "未"), ("寅", "午", "戌"), ("巳", "酉", "丑")]
SAN_HE_NAME = {("申", "子", "辰"): "水局", ("亥", "卯", "未"): "木局",
               ("寅", "午", "戌"): "火局", ("巳", "酉", "丑"): "金局"}

CHONG = {"子": "午", "午": "子", "丑": "未", "未": "丑", "寅": "申", "申": "寅",
         "卯": "酉", "酉": "卯", "辰": "戌", "戌": "辰", "巳": "亥", "亥": "巳"}

HAI = [("子", "未"), ("丑", "午"), ("寅", "巳"), ("卯", "辰"), ("申", "亥"), ("酉", "戌")]

ZHI_SHENGXIAO = {"子": "鼠", "丑": "牛", "寅": "虎", "卯": "兔", "辰": "龙", "巳": "蛇",
                 "午": "马", "未": "羊", "申": "猴", "酉": "鸡", "戌": "狗", "亥": "猪"}
SHENGXIAO_ZHI = {v: k for k, v in ZHI_SHENGXIAO.items()}
SHENGXIAO_LIST = ["鼠", "牛", "虎", "兔", "龙", "蛇", "马", "羊", "猴", "鸡", "狗", "猪"]
# v1.9.5：生肖统一两字显示（地支 + 生肖），如 子鼠 / 丑牛 … 亥猪。
#   顺序与 SHENGXIAO_LIST 对齐（即地支顺序），供下拉框逐项配对。
SHENGXIAO_2CHAR = ["%s%s" % (z, s) for z, s in ZHI_SHENGXIAO.items()]
# 单字生肖 → 两字（用于显示层统一转换，底层数据仍保持单字以兼容 findData 联动）。
ANIMAL_TO_2CHAR = {s: "%s%s" % (z, s) for z, s in ZHI_SHENGXIAO.items()}

WEEK_CN = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
WEEK_EN = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"]
MONTH_EN = ["JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE",
            "JULY", "AUGUST", "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER"]

# 农历月别称 → 标准月名（用于行事历匹配）
LUNAR_MONTH_ALIAS = {"正": "正", "一": "正", "二": "二", "三": "三", "四": "四", "五": "五",
                     "六": "六", "七": "七", "八": "八", "九": "九", "十": "十",
                     "冬": "冬", "十一": "冬", "腊": "腊", "十二": "腊"}

# --------------------------------------------------------------------------
# 六、吉凶颜色（穿衣五行：大吉=生我者色，次吉=同我者色，不宜=克我者色）
# --------------------------------------------------------------------------

GAN_WUXING = {"甲": "木", "乙": "木", "丙": "火", "丁": "火", "戊": "土", "己": "土",
              "庚": "金", "辛": "金", "壬": "水", "癸": "水"}
WUXING_COLOR = {"木": "青、绿", "火": "红、紫", "土": "黄、棕", "金": "白、金、银", "水": "黑、蓝、灰"}
SHENG_SRC = {"木": "水", "火": "木", "土": "火", "金": "土", "水": "金"}   # 生我者
BE_KE = {"木": "金", "金": "火", "火": "水", "水": "土", "土": "木"}       # 克我者

# --------------------------------------------------------------------------
# 七、法定假日 / 调休上班（数据与导入逻辑见 calendar_app/holidays.py）
# --------------------------------------------------------------------------
# v1.9.18：内置表 + 用户导入覆盖都搬到 `calendar_app/holidays.py`，此处只做兼容再导出。
# `get_holiday` / `is_makeup_workday` / `merged_years` 自该模块导入（见文件头 import）。
STATUTORY_RANGES = {y: [(n, s, e) for n, s, e in v["holidays"]]
                    for y, v in BUILTIN_YEARS.items()}


def _safe(fn, default="—"):
    try:
        v = fn()
        if v is None or v == "":
            return default
        return v
    except Exception:
        return default


def get_lucky_hours(lunar) -> list:
    """当日黄道吉时列表：[(时辰干支, 时辰名, 值神, 'HH:MM-HH:MM')]。"""
    out = []
    try:
        for t in lunar.getTimes():
            if t.getTianShenLuck() == "吉":
                gz = t.getGanZhi()
                zhi_name = gz[1] + "时"
                out.append((gz, zhi_name, t.getTianShen(),
                            "%s-%s" % (t.getMinHm(), t.getMaxHm())))
    except Exception:
        pass
    return out


def get_lucky_colors(lunar) -> dict:
    """当日穿衣五行吉凶颜色。"""
    try:
        gan = lunar.getDayInGanZhi()[0]
        x = GAN_WUXING.get(gan)
        if not x:
            return {}
        return {
            "大吉": WUXING_COLOR[SHENG_SRC[x]],
            "次吉": WUXING_COLOR[x],
            "不宜": WUXING_COLOR[BE_KE[x]],
        }
    except Exception:
        return {}


# --------------------------------------------------------------------------
# 五之二、幸运数字（v1.9.32）
# --------------------------------------------------------------------------
# 口径：**河图数**——「天一生水，地六成之；地二生火，天七成之；天三生木，
# 地八成之；地四生金，天九成之；天五生土，地十成之」。
# 即 水 1/6、火 2/7、木 3/8、金 4/9、土 5/10，每行取「成数 + 生数」两个数。
# 取**当日日干**的五行（与幸运色同一基准，见 `get_lucky_colors`），保证
# 「颜色」与「数字」两栏同源、不会出现「火日配木数」这类自相矛盾。
# 不用 `getDayNaYin`（纳音五行逐日不同、与颜色栏基准不一致）也不用四柱全局
# 五行统计（会摊平、天天 3~4 个数字，失去「当日」含义）。
HETU_NUMBERS = {"水": (1, 6), "火": (2, 7), "木": (3, 8), "金": (4, 9), "土": (5, 10)}


def get_lucky_numbers(lunar) -> list:
    """当日幸运数字（河图数，按日干五行取一对）。"""
    try:
        gan = lunar.getDayInGanZhi()[0]
        x = GAN_WUXING.get(gan)
        if not x:
            return []
        return list(HETU_NUMBERS[x])
    except Exception:
        return []


def build_advice(info: dict) -> dict:
    """按事业 / 感情 / 出行 / 财务生成当日简明建议（规则版）。"""
    zhixing = info.get("zhixing", "")
    ttype = info.get("tianshen_type", "")
    ts = info.get("tianshen", "")
    yi, ji = set(info.get("yi") or []), set(info.get("ji") or [])
    score = info.get("fortune_score", 50)

    # ---- 事业 ----
    if zhixing in ("成", "开", "定"):
        a = "建除%s日、利推进新事，宜主动汇报、签约立项" % zhixing
    elif zhixing in ("建", "执", "除", "满"):
        a = "建除%s日、按计划推进即可，宜理顺手头事务" % zhixing
    elif zhixing in ("破", "闭"):
        a = "建除%s日、不宜新开大项，宜守成、复盘理旧" % zhixing
    else:
        a = "平日守常，宜按部就班、勿冒进"
    if "签约" in ji or "开市" in ji:
        a += "；今日忌签约开市，重要合同缓一缓"
    if ttype == "黄道":
        a += "（%s%s助势）" % (ts, ttype)

    # ---- 感情 ----
    if "嫁娶" in yi or "订婚" in yi or "不将" in (info.get("jishen") or []):
        g = "情感氛围佳，宜约会、联络、谈婚论嫁"
    elif "嫁娶" in ji:
        g = "情缘平平，宜细水长流，不宜争执翻旧账"
    else:
        g = "情感平稳，宜多沟通陪伴，少猜疑"
    if "六冲" in str(info.get("zodiac_tags", "")) or score < 40:
        g += "；今日易情绪起伏，忍让为先"

    # ---- 出行 ----
    if "出行" in ji or "远行" in ji:
        c = "忌远行奔波，短途尚可，出行留意路况"
    elif "出行" in yi or "赴任" in yi:
        c = "宜出行赴任、外务交涉，路上遇贵几率高"
    else:
        c = "出行平常，出门看天色、返程趁早"
    if "白虎" in (info.get("xiongsha") or []) or "灾煞" in (info.get("xiongsha") or []):
        c += "；凶煞当值，防磕碰意外，勿登高涉水"

    # ---- 财务 ----
    if "纳财" in yi or "收账" in yi or "求财" in yi:
        b = "财路尚通，宜收款、对账、推进回款"
    elif "纳财" in ji or "求财" in ji:
        b = "忌大额支出与投资，捂好钱包"
    else:
        b = "财运平常，量入为出、稳健为上"
    xs = set(info.get("xiongsha") or [])
    if "大耗" in xs or "小耗" in xs:
        b += "；防破小财，勿冲动消费"
    if "五虚" in xs:
        b += "；忌开仓放贷、合伙投钱"

    return {"事业": a, "感情": g, "出行": c, "财务": b}


def _lunar_month_size(lunar) -> bool:
    """农历当月是否为大月（30 天）。lunar-python 无直接接口，用下月初一倒推。"""
    try:
        from lunar_python import Lunar
        # 找本月的天数：从当月初一逐日前进到下月初一
        first = Lunar.fromYmd(lunar.getYear(), abs(lunar.getMonth()), 1)
        day = first
        for i in range(1, 32):
            day = day.next(1)
            if abs(day.getMonth()) != abs(first.getMonth()) or day.getYear() != first.getYear():
                return i >= 30
        return False
    except Exception:
        return True


# --------------------------------------------------------------------------
# 四、当日排盘
# --------------------------------------------------------------------------

def get_day_info(d: date) -> dict:
    """取某公历日期的完整通胜信息。"""
    solar = Solar.fromYmd(d.year, d.month, d.day)
    lunar = solar.getLunar()

    zhixing = _safe(lunar.getZhiXing, "平")
    tianshen = _safe(lunar.getDayTianShen, "—")
    tianshen_type = _safe(lunar.getDayTianShenType, "—")   # 黄道 / 黑道
    tianshen_luck = _safe(lunar.getDayTianShenLuck, "—")
    jishen = _safe(lunar.getDayJiShen, [])
    xiongsha = _safe(lunar.getDayXiongSha, [])
    strict_yi = _safe(lunar.getDayYi, [])
    strict_ji = _safe(lunar.getDayJi, [])

    # ---- 宽松口径宜忌合成（两广·港澳通书） ----
    score = {}
    w_zx, w_ts, w_shen, w_sha = 3.0, 2.5, 1.2, 1.6

    def add(items, weight):
        for it in (items or []):
            if it:
                score[it] = score.get(it, 0.0) + weight

    zx_yj = ZHIXING_YIJI.get(zhixing, ([], []))
    add(zx_yj[0], w_zx)
    add(zx_yj[1], -w_zx)
    ts_yj = TIANSHEN_YIJI.get(tianshen, ([], []))
    add(ts_yj[0], w_ts)
    add(ts_yj[1], -w_ts)
    add([s for s in jishen if s in HUANG_DAO_SHEN or s in ("天德", "月德", "三合", "六合", "母仓", "不将")], w_shen)
    add(xiongsha, -w_sha)

    yi = [k for k, v in score.items() if v >= 2.4]
    ji = [k for k, v in score.items() if v <= -2.4]
    yi.sort(key=lambda x: -score[x])
    ji.sort(key=lambda x: score[x])
    if not yi:
        yi = strict_yi[:6]
    if not ji:
        ji = strict_ji[:6]

    # ---- 整体运势打分 ----
    fs = 55.0
    fs += ZHIXING_SCORE.get(zhixing, 0)
    fs += 12.0 if tianshen in HUANG_DAO_SHEN else -8.0
    fs += min(len(jishen), 6) * 1.5 - min(len(xiongsha), 6) * 1.5
    fs = max(5, min(98, round(fs)))
    if fs >= 78:
        grade, grade_tip = "上吉", "诸事易成，宜把握良机、积极进取"
    elif fs >= 64:
        grade, grade_tip = "吉", "大体顺遂，宜按计划推进要事"
    elif fs >= 50:
        grade, grade_tip = "平", "平顺无奇，宜守常、理旧务"
    elif fs >= 36:
        grade, grade_tip = "凶", "暗藏阻滞，宜守不宜攻、谨慎行事"
    else:
        grade, grade_tip = "大凶", "诸事宜守，宜静养、避争端、勿举大事"

    # ---- 节气（v1.9.29 用户要求「节气应该当天显示」）---
    # 只取**当天**的节气：`lunar.getJieQi()` 仅在节气当日返回名称，其余日子为空。
    # 旧实现会回退成「下一个节气（将至）」，导致中间那格整年都在倒数下一个节气，
    # 与「今天是什么日子」无关 —— 该回退已删除。
    jieqi = _safe(lunar.getJieQi, "")
    # v1.9.30：**只给页头副行用**的「下一个节气」。
    # 用户口径：中间格必须「节气当天才显示」（v1.9.29 已改），但页头右上那行
    # 要「沿用上一版本」——也就是「节气 冬至（将至）」的下一节气提示。
    # 两者拆成两个字段：`jieqi` 仅当日、`jieqi_next` 恒为下一个节气（不带后缀，
    # 后缀「（将至）」由 page 侧拼，避免和旧数据里的「（将至）」二次叠加）。
    jieqi_next = ""
    if not jieqi:
        _next = getattr(lunar, "getNextJieQi", None)
        if _next is not None:
            try:
                jieqi_next = _next().getName()
            except Exception:
                jieqi_next = ""
    # ---- 农历节日（含道家三元节：上元 / 中元 / 下元）----
    # `getFestivals()` 是主流农历节日（春节 / 元宵 / 端午 / 中秋…），
    # `getOtherFestivals()` 是民俗与道家节日（中元 / 下元 / 祭灶 / 顺星…）；
    # 主流在前 ⇒ 同日多个时优先展示更通行的那个。
    festivals = []
    for _fn in (getattr(lunar, "getFestivals", None),
                getattr(lunar, "getOtherFestivals", None)):
        if _fn is None:
            continue
        try:
            for _name in (_fn() or []):
                if _name and _name not in festivals:
                    festivals.append(_name)
        except Exception:
            pass
    festival = festivals[0] if festivals else ""

    # ---- 中国道教节日（v1.9.32）----
    # `getFestivals()` / `getOtherFestivals()` 只覆盖主流民俗节日（春节 / 端午 /
    # 中元 / 下元 …），覆盖面远小于《中国道教节日》全表（天腊之辰 / 三会日 /
    # 郝真人圣诞 / 斗姆元君圣诞 …）。故并入 `calendar_app/daojiao.py` 的自建表。
    # 口径：闰月不加节（道教节日全按正腊月的序数记）；冬至 / 夏至两个节令
    # 另有圣诞（元始天尊 / 灵宝天尊），由 `dao_festivals()` 一并补入。
    dao_list = dao_festivals(abs(lunar.getMonth()), lunar.getDay(),
                             jieqi=jieqi, leap=lunar.getMonth() < 0)
    leap = lunar.getMonth() < 0
    month_cn = lunar.getMonthInChinese()
    info = {
        "date": d,
        "week_cn": WEEK_CN[d.weekday()],
        "week_en": WEEK_EN[d.weekday()],
        "month_en": MONTH_EN[d.month - 1],
        "lunar_year_cn": lunar.getYearInGanZhi(),
        "lunar_year_shengxiao": lunar.getYearShengXiao(),
        "lunar_month_cn": ("闰" if leap else "") + month_cn + "月",
        "lunar_month_plain": month_cn,          # 农历月名（无闰字，用于匹配行事历）
        "lunar_month_num": abs(lunar.getMonth()),   # 农历月数 1..12（闰月取月号，供起卦）
        "lunar_day_cn": lunar.getDayInChinese(),
        "lunar_day_num": lunar.getDay(),             # 农历日数 1..30（供起卦）
        "lunar_month_size": ("大" if _lunar_month_size(lunar) else "小"),
        "year_ganzhi": lunar.getYearInGanZhi(),
        "month_ganzhi": lunar.getMonthInGanZhi(),
        "day_ganzhi": lunar.getDayInGanZhi(),
        "day_shengxiao": lunar.getDayShengXiao(),
        "day_zhi": lunar.getDayInGanZhi()[-1],
        "jieqi": jieqi,
        # v1.9.30：页头副行的「下一个节气」（当日无节气时非空），仅用于提示文案
        "jieqi_next": jieqi_next,
        # v1.9.29：农历/道家节日（首个用于中间格与页头副行展示，全量留档供悬停/调试）
        "festival": festival,
        "festivals": festivals,
        # v1.9.32：中国道教节日（全量，保序去重；首个用于中间格标题）
        "daojiao": dao_list,
        "daojiao_first": dao_list[0] if dao_list else "",
        "zhixing": zhixing,
        "tianshen": tianshen,
        "tianshen_type": tianshen_type,
        "tianshen_luck": tianshen_luck,
        "jishen": jishen,
        "xiongsha": xiongsha,
        "yi": yi[:10],
        "ji": ji[:10],
        "lu": _safe(lunar.getDayLu, "—"),
        "chong": _safe(lunar.getDayChongDesc, "—"),
        "pos_cai": _safe(lunar.getDayPositionCaiDesc, "—"),
        "pos_xi": _safe(lunar.getDayPositionXiDesc, "—"),
        "pos_fu": _safe(lunar.getDayPositionFuDesc, "—"),
        "pos_tai": _safe(lunar.getDayPositionTai, "—"),
        "fortune_score": fs,
        "fortune_grade": grade,
        "fortune_tip": grade_tip,
    }
    # 扩展：法定假日 / 双休日 / 今日卦象 / 吉时 / 吉凶颜色 / 分项建议 / 箴言谶言
    info["holiday"] = get_holiday(d)
    # v1.9.17：双休日（周六 / 周日）同样走红色主题（用户反馈「让双休日也改为红色」）。
    # 与 holiday 分开存：holiday 用于「法定假日 · xx」文案，weekend 仅参与配色判定，
    # 避免周末被误标成法定假日。
    info["weekend"] = d.weekday() >= 5
    # v1.9.18：调休上班日（周末但被国务院调为工作日）→ 不触发红色主题（用户反馈
    # 「今天按照国内是调休，虽然是周末但是是上班的」）。页头另行标注「调休上班」。
    info["workday"] = is_makeup_workday(d)
    info["gua"] = daily_gua(info)
    # v1.9.22：今日二十八宿值日（用户要求「在红框处加入当日对应 28 星宿图」）。
    # 宿名 / 七曜 / 宿禽 / 吉凶 / 四象 / 方位全部取自 lunar_python；
    # 星图线稿见 calendar_app/xiu28.py（依古刻本人工定稿的归一化线稿）。
    info["xiu"] = _safe(lunar.getXiu, "")
    info["xiu_zheng"] = _safe(lunar.getZheng, "")
    info["xiu_animal"] = _safe(lunar.getAnimal, "")
    info["xiu_luck"] = _safe(lunar.getXiuLuck, "")
    info["xiu_shou"] = _safe(lunar.getShou, "")
    info["xiu_gong"] = _safe(lunar.getGong, "")
    info["lucky_hours"] = get_lucky_hours(lunar)
    info["lucky_colors"] = get_lucky_colors(lunar)
    info["lucky_numbers"] = get_lucky_numbers(lunar)   # v1.9.32 河图数
    info["advice"] = build_advice(info)
    info["wisdom"] = get_daily_wisdom(d)
    return info


# --------------------------------------------------------------------------
# 五、生肖当日运势（合冲派，参考钦天监 zodiac.py）
# --------------------------------------------------------------------------

def analyze_zodiac_day(info: dict, shengxiao: str) -> dict:
    """分析指定生肖在本日的运势。"""
    zhi = SHENGXIAO_ZHI.get(shengxiao)
    if not zhi:
        return {"tags": ["—"], "score": info["fortune_score"], "text": "请选择有效生肖。", "tips": []}

    day_zhi = info["day_zhi"]
    tags, tips = [], []

    if zhi == day_zhi:
        tags.append("值日")
        tips.append("与本日地支同气，气场相合，宜顺势而为、稳中求进")

    if LIU_HE.get(zhi) == day_zhi or LIU_HE.get(day_zhi) == zhi:
        tags.append("六合")
        tips.append("与日支六合，人和气顺，易得贵人助力")

    san_group = next((g for g in SAN_HE_GROUPS if zhi in g and day_zhi in g), None)
    if san_group:
        tags.append("三合" + SAN_HE_NAME[san_group])
        tips.append("与日支三合%s，气势相投、合力成事" % SAN_HE_NAME[san_group])

    if CHONG.get(zhi) == day_zhi:
        tags.append("六冲")
        tips.append("与日支六冲，动中生变，情绪与行程易起伏，大事缓议")

    if (zhi, day_zhi) in HAI or (day_zhi, zhi) in HAI:
        tags.append("六害")
        tips.append("与日支六害，暗中小人使绊、细事相扰，谨防口舌")

    xing_pairs = [("子", "卯"), ("寅", "巳"), ("巳", "申"), ("丑", "戌"), ("戌", "未")]
    self_xing = {"辰", "午", "酉", "亥"}
    if (zhi, day_zhi) in xing_pairs or (day_zhi, zhi) in xing_pairs:
        tags.append("相刑")
        # v1.9.10：英文词 friction → 「摩擦」（用户反馈「文字中如有英文则翻译为中文」）。
        tips.append("与日支相刑，摩擦易起，忍让为先，不宜争执硬顶")
    if zhi == day_zhi and zhi in self_xing:
        tags.append("自刑")
        tips.append("值日且自刑，易自寻烦恼，放宽心、不钻牛角尖")

    if not tags:
        tags.append("中性")
        tips.append("与日支无刑合冲害，平常心度过，按部就班即可")

    # 生肖分 = 日整体分 + 关系修正
    adj = 0.0
    for t in tags:
        if t.startswith("三合") or t == "六合":
            adj += 12
        elif t == "值日":
            adj += 6
        elif t == "六冲":
            adj -= 15
        elif t == "六害":
            adj -= 10
        elif t in ("相刑", "自刑"):
            adj -= 8
    zscore = max(5, min(98, round(info["fortune_score"] + adj)))

    text = "%s日（%s）见%s：%s。今日冲煞：%s。" % (
        info["day_ganzhi"], info["day_shengxiao"], shengxiao,
        "、".join(tags), info["chong"])
    return {"tags": tags, "score": zscore, "text": text, "tips": tips}


# --------------------------------------------------------------------------
# 六、每日箴言 / 谶言（与钦天监 page_today 同源口径，按日期种子取当日）
# --------------------------------------------------------------------------

WISDOM_MAXIMS = [
    "满招损，谦受益。",
    "三思而后行。",
    "知足者常乐。",
    "上善若水，利万物。",
    "厚德方能载物。",
    "静以修身，俭养德。",
    "知行合一，事乃成。",
    "言必信，行必果。",
    "己所不欲勿施于人。",
    "勿以恶小而为之。",
    "勿以善小而不为。",
    "三人行必有我师。",
    "温故而知新。",
    "学而不思则罔。",
    "思而不学则殆。",
    "君子坦荡荡。",
    "小人长戚戚。",
    "志当存高远。",
    "淡泊以明志。",
    "宁静以致远。",
    "千里之行始于足下。",
    "滴水穿石，贵在恒。",
    "聚沙成塔，集腋成裘。",
    "积少成多，积善成德。",
    "勤能补拙是良训。",
    "天道酬勤，力耕不欺。",
    "一寸光阴一寸金。",
    "少壮不努力老大徒伤悲。",
    "海纳百川，有容乃大。",
    "壁立千仞，无欲则刚。",
    "穷则独善其身。",
    "达则兼济天下。",
    "生于忧患，死于安乐。",
    "得道多助，失道寡助。",
    "天时地利人和。",
    "知己知彼百战不殆。",
    "仁者无敌于天下。",
    "和气生财，家和万事兴。",
    "百善孝为先。",
    "诚信乃立身之本。",
    "忍一时风平浪静。",
    "路遥知马力，日久见人心。",
    "良药苦口利于病。",
    "忠言逆耳利于行。",
    "水至清则无鱼。",
    "人至察则无徒。",
    "大智若愚，大巧若拙。",
    "祸兮福之所倚。",
    "福兮祸之所伏。",
    "无为而无不为。",
    "慎终如始，则无败事。",
    "欲速则不达。",
    "工欲善其事，必先利其器。",
    "玉不琢，不成器。",
    "人不学，不知道。",
    "凡事预则立，不预则废。",
    "临渊羡鱼，不如退而结网。",
]

OMENS = [
    "紫微星暗，天下易主。",
    "白虹贯日，国必有丧。",
    "荧惑守心，天子避舍。",
    "双日凌空，霸主重临。",
    "龙困浅滩，终有腾达。",
    "黑云压城，城摧人亡。",
    "草木皆兵，风声鹤唳。",
    "天机不可轻易泄露。",
    "血光之灾，避无可避。",
    "月满则亏，水满则溢。",
    "盛极必衰，否极泰来。",
    "九星连珠，时空倒转。",
    "赤马红羊，劫数难逃。",
    "五星出东方，利中国。",
    "亡秦必楚，楚虽三户。",
    "苍天已死，黄天当立。",
    "岁在甲子，天下大吉。",
    "石人一只眼，天下尽反。",
    "莫道石人一只眼。",
    "十千儿女出长安。",
    "金刀之谶，不绝如缕。",
    "帝星摇曳，宫闱生变。",
    "太白昼见，女主昌。",
    "女主武王代有天下。",
    "点检作天子。",
    "彗星袭月，刺客行。",
    "黄旗紫盖，见于东南。",
    "王与马，共天下。",
    "五胡乱华，神州陆沉。",
    "东海扬尘，沧海桑田。",
    "山雨欲来风满楼。",
    "黑兔走入青龙穴。",
    "十八子，主神器。",
    "木子当兴，桃李子。",
    "弓长张，坐天下。",
    "刘氏当王，李氏为辅。",
    "代汉者，当涂高也。",
    "千里草，何青青。",
    "十日卜，不得生。",
    "雨血飞，天鼓鸣。",
    "地裂山崩，国本动摇。",
    "牝鸡司晨，惟家之索。",
    "白鱼入舟，天命有归。",
    "神龟出洛，凤鸟不至。",
    "桑条无叶土生烟。",
    "赤光绕室，异香经宿。",
    "刀枪入库，马放南山。",
    "太平日久，干戈再起。",
    "真人出世，河清海晏。",
    "黄河清，圣人出。",
    "圣人无父，感天而生。",
    "天门开，地户闭。",
    "铜山西崩，洛钟东应。",
    "杞国无事忧天倾。",
    "大荒之中，有山名天台。",
    "青气上升，赤气下降。",
    "白骨露于野，千里无鸡鸣。",
    "一将功成万骨枯。",
    "血染山河，日月无光。",
    "劫后余生，凤凰涅槃。",
]


def get_daily_wisdom(d: date) -> dict:
    """按日期种子返回当日箴言（修身格言）与谶言（当日征兆）。

    箴言 57 条 / 谶言 60 条，各自独立按日期种子取模选取，同一天固定，
    不同天在各自库内轮转。

    ⚠ 两库**长度不等**（v1.8.5 删掉 3 条超 10 字的箴言后 57 : 60），故不存在
    「组合周期 = 60 天」这种整齐的循环 —— 两库周期分别是 57 / 60 天，最小公倍数
    1140 天，实际观感上不会出现明显重复排布。
    ⚠ 库内所有条目都**必须 ≤ 10 字**：右侧竖排区块上限是 5 行 × 2 列，超过 10 字
    会被 `CalendarPage._wisdom_chars()` 截断，条目显示不全。新增条目请先量字数。
    """
    ymd = "%04d%02d%02d" % (d.year, d.month, d.day)
    seed = sum(ord(c) * (i + 1) for i, c in enumerate(ymd))
    return {"zhenyan": WISDOM_MAXIMS[seed % len(WISDOM_MAXIMS)],
            "chenyan": OMENS[(seed + 7) % len(OMENS)]}


# --------------------------------------------------------------------------
# 八字排盘与每日推演（v1.3.0）
# --------------------------------------------------------------------------
GAN_HE = {"甲": "己", "己": "甲", "乙": "庚", "庚": "乙",
          "丙": "辛", "辛": "丙", "丁": "壬", "壬": "丁",
          "戊": "癸", "癸": "戊"}                                   # 天干五合
GAN_CHONG_PAIRS = [("甲", "庚"), ("庚", "甲"), ("乙", "辛"), ("辛", "乙"),
                   ("丙", "壬"), ("壬", "丙"), ("丁", "癸"), ("癸", "丁")]
ZHI_XING_PAIRS = [("子", "卯"), ("卯", "子"), ("寅", "巳"), ("巳", "寅"),
                  ("巳", "申"), ("申", "巳"), ("丑", "戌"), ("戌", "丑"),
                  ("戌", "未"), ("未", "戌")]
# --------------------------------------------------------------------------
# 五-B、子平法专业评分底座（v1.9.15）
#   日主强弱（得令/得地/得势 → 五行力量）→ 扶抑取喜用神 → 流日契合度。
#   数据口径：《渊海子平》《三命通会》通行藏干与人元司令比例。
# --------------------------------------------------------------------------

GAN_YINYANG = {"甲": 1, "乙": -1, "丙": 1, "丁": -1, "戊": 1,
               "己": -1, "庚": 1, "辛": -1, "壬": 1, "癸": -1}   # 1=阳 -1=阴

WUXING_SHENG = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}  # 我生（食伤）
WUXING_KE = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}     # 我克（财）

# 地支藏干：本气 / 中气 / 余气 的加权比例
ZHI_CANGGAN = {
    "子": [("癸", 1.0)],
    "丑": [("己", 0.6), ("癸", 0.3), ("辛", 0.1)],
    "寅": [("甲", 0.6), ("丙", 0.3), ("戊", 0.1)],
    "卯": [("乙", 1.0)],
    "辰": [("戊", 0.6), ("乙", 0.3), ("癸", 0.1)],
    "巳": [("丙", 0.6), ("庚", 0.3), ("戊", 0.1)],
    "午": [("丁", 0.7), ("己", 0.3)],
    "未": [("己", 0.6), ("丁", 0.3), ("乙", 0.1)],
    "申": [("庚", 0.6), ("壬", 0.3), ("戊", 0.1)],
    "酉": [("辛", 1.0)],
    "戌": [("戊", 0.6), ("辛", 0.3), ("丁", 0.1)],
    "亥": [("壬", 0.7), ("甲", 0.3)],
}

# 月令旺衰：由生月地支定季节，再查五行「旺相休囚死」
WANG_STAGE_SEASON = {"寅": "春", "卯": "春", "辰": "土",
                     "巳": "夏", "午": "夏", "未": "土",
                     "申": "秋", "酉": "秋", "戌": "土",
                     "亥": "冬", "子": "冬", "丑": "土"}
WANG_STAGE_TABLE = {
    "春": {"木": "旺", "火": "相", "水": "休", "金": "囚", "土": "死"},
    "夏": {"火": "旺", "土": "相", "木": "休", "水": "囚", "金": "死"},
    "秋": {"金": "旺", "水": "相", "土": "休", "火": "囚", "木": "死"},
    "冬": {"水": "旺", "木": "相", "金": "休", "土": "囚", "火": "死"},
    "土": {"土": "旺", "金": "相", "火": "休", "木": "囚", "水": "死"},   # 辰未戌丑 四季土月
}
WANG_STAGE_SCORE = {"旺": 1.0, "相": 0.75, "休": 0.5, "囚": 0.3, "死": 0.15}

# 流日与四柱逐柱比对的亲近权重（日柱最亲、月柱次之；年 / 时较疏）
_ZHI_POS_W = {0: 0.6, 1: 1.0, 2: 1.3, 3: 0.8}
_GAN_POS_W = {0: 0.6, 1: 1.0, 3: 0.7}


def shishen(ri_gan: str, other_gan: str) -> str:
    """十神：以日主 `ri_gan` 为基准，判 `other_gan` 的十神名（比肩…正印）。"""
    a = GAN_WUXING.get(ri_gan)
    b = GAN_WUXING.get(other_gan)
    if not a or not b:
        return "—"
    same = GAN_YINYANG.get(ri_gan) == GAN_YINYANG.get(other_gan)
    if b == a:
        return "比肩" if same else "劫财"
    if WUXING_SHENG[a] == b:
        return "食神" if same else "伤官"      # 我生
    if WUXING_KE[a] == b:
        return "偏财" if same else "正财"      # 我克
    if BE_KE[a] == b:
        return "七杀" if same else "正官"      # 克我
    if SHENG_SRC[a] == b:
        return "偏印" if same else "正印"      # 生我
    return "—"


def wang_stage(wuxing: str, month_zhi: str) -> str:
    """五行在生月（月支）所处的「旺 / 相 / 休 / 囚 / 死」。"""
    return WANG_STAGE_TABLE.get(WANG_STAGE_SEASON.get(month_zhi, "土"),
                                {}).get(wuxing, "休")


def day_master_profile(pillars) -> dict:
    """**日主强弱**与**喜用神 / 忌神**（扶抑法）。

    做法（子平通行口径）：
      ① 逐柱累计五行力量 —— 天干按位置加权重（月干最重），地支按**藏干本气/中气/余气**
         比例折算后再按位置加权重（**月支权重最高=3.0**，即「得令」；日支 2.0=「得地」）。
      ② 帮身 = 比劫（同我）+ 印（生我）；耗身 = 食伤（我生）+ 财（我克）+ 官杀（克我）。
      ③ 身强率 = 帮身 / (帮身 + 耗身)，≥0.5 判**身强**。
      ④ 扶抑取用：**身强喜克泄耗**（官杀 / 食伤 / 财），**身弱喜生扶**（印 / 比劫）。

    :return: {"ri_gan","ri_wx","ratio","strong","stage","xi","ji","power"}
    """
    ri_gan = pillars[2][0]
    ri_wx = GAN_WUXING[ri_gan]
    yue_zhi = pillars[1][-1] if pillars[1] and len(pillars[1]) > 1 else ""
    gan_w = {0: 1.0, 1: 1.5, 3: 1.0}            # 年干 / 月干 / 时干（日干即日主，不计入）
    zhi_w = {0: 1.5, 1: 3.0, 2: 2.0, 3: 1.5}    # 年支 / 月支 / 日支 / 时支
    power = {w: 0.0 for w in ("木", "火", "土", "金", "水")}
    for i, p in enumerate(pillars):
        if not p or len(p) < 2:
            continue
        if i != 2:
            power[GAN_WUXING[p[0]]] += gan_w.get(i, 1.0)
        for cg, ratio in ZHI_CANGGAN.get(p[-1], []):
            power[GAN_WUXING[cg]] += zhi_w.get(i, 1.0) * ratio
    helper = power[ri_wx] + power[SHENG_SRC[ri_wx]]                     # 帮身：比劫 + 印
    drain = (power[WUXING_SHENG[ri_wx]] + power[WUXING_KE[ri_wx]]
             + power[BE_KE[ri_wx]])                                     # 耗身：食伤 + 财 + 官杀
    ratio = helper / (helper + drain) if (helper + drain) > 0 else 0.5
    strong = ratio >= 0.5
    if strong:
        xi = [BE_KE[ri_wx], WUXING_SHENG[ri_wx], WUXING_KE[ri_wx]]      # 官杀 / 食伤 / 财
        ji = [SHENG_SRC[ri_wx], ri_wx]                                  # 印 / 比劫
    else:
        xi = [SHENG_SRC[ri_wx], ri_wx]
        ji = [BE_KE[ri_wx], WUXING_SHENG[ri_wx], WUXING_KE[ri_wx]]
    return {"ri_gan": ri_gan, "ri_wx": ri_wx, "ratio": ratio, "strong": strong,
            "stage": wang_stage(ri_wx, yue_zhi), "xi": xi, "ji": ji, "power": power}


# --------------------------------------------------------------------------
# 五-C、个人化修正项（v1.9.16）
#   个人分 = 「本命生肖分」＋「个人化修正」；修正 = 用神五行契合 + 逐柱干支关系。
#   剪掉结构性正偏后压缩到 ±10 以内，保证：① 年均中性；② 不偏离本命生肖分超 10 分。
# --------------------------------------------------------------------------

_JIAZI_CACHE = None
_REFINE_BASELINE_CACHE = {}


def _jiazi_pairs():
    """60 甲子的 (天干, 地支) 序列（模块级缓存）。"""
    global _JIAZI_CACHE
    if _JIAZI_CACHE is None:
        gans, zhis = "甲乙丙丁戊己庚辛壬癸", "子丑寅卯辰巳午未申酉戌亥"
        _JIAZI_CACHE = [(gans[i % 10], zhis[i % 12]) for i in range(60)]
    return _JIAZI_CACHE


def _daily_load(d_gan: str, d_zhi: str) -> dict:
    """流日「天干 + 地支藏干」折成五行供输量 {五行: 权重}。"""
    load = {GAN_WUXING[d_gan]: 1.0}
    for cg, r in ZHI_CANGGAN.get(d_zhi, []):
        wx = GAN_WUXING[cg]
        load[wx] = load.get(wx, 0.0) + r
    return load


def _xi_supply(load: dict, xi, ji) -> float:
    """把五行供输按「喜用 +／忌神 −」折成契合度，并按「均匀日」期望去偏。

    ⚠ 去偏原因：身强有 3 个喜用（官杀/食伤/财）而身弱只有 2 个（印/比劫），
    若直接累计，**身强命盘会因「喜用更多」而系统性高出约 6 分**，故减掉这层
    与命理无关的偏置，使身强 / 身弱两种命盘的分布可比。
    """
    ys = 0.0
    for e, v in load.items():
        if e in xi:
            ys += v
        elif e in ji:
            ys -= v
    return ys - sum(load.values()) * (len(xi) - len(ji)) / 5.0


def _gan_zhi_terms(pillars, d_gan: str, d_zhi: str):
    """逐柱比对「流日干支」与四柱：返回 (地支项, 天干项)（已各自封顶）。"""
    zhi_term, gan_term = 0.0, 0.0
    d_wx = GAN_WUXING.get(d_gan)
    for i, p in enumerate(pillars):
        if not p or len(p) < 2:
            continue
        zw, gw = _ZHI_POS_W.get(i, 0.8), _GAN_POS_W.get(i, 0.7)
        uz, ug = p[-1], p[0]
        if LIU_HE.get(uz) == d_zhi or LIU_HE.get(d_zhi) == uz:
            zhi_term += 5.0 * zw
        if CHONG.get(uz) == d_zhi:
            zhi_term -= 7.0 * zw
        if (uz, d_zhi) in HAI or (d_zhi, uz) in HAI:
            zhi_term -= 3.5 * zw
        if (uz, d_zhi) in ZHI_XING_PAIRS or (d_zhi, uz) in ZHI_XING_PAIRS:
            zhi_term -= 3.5 * zw
        if next((g for g in SAN_HE_GROUPS if uz in g and d_zhi in g), None):
            zhi_term += 4.0 * zw
        if i == 2:                                        # 日主本身与流日干的关系
            if GAN_HE.get(ug) == d_gan:
                gan_term += 5.0
            elif (ug, d_gan) in GAN_CHONG_PAIRS:
                gan_term -= 5.0
            elif GAN_WUXING[ug] == d_wx:
                gan_term += 2.0
        else:
            if GAN_HE.get(ug) == d_gan:
                gan_term += 3.5 * gw
            elif (ug, d_gan) in GAN_CHONG_PAIRS:
                gan_term -= 3.5 * gw
            elif GAN_WUXING[ug] == d_wx:
                gan_term += 1.2 * gw
    return (max(-14.0, min(14.0, zhi_term)), max(-9.0, min(9.0, gan_term)))


def refine_baseline(pillars, prof) -> float:
    """本命盘「个人化修正」在 60 甲子均匀分布下的期望值（模块级缓存）。

    六合(1/12) + 三合(3/12) 的命中率高于 六冲(1/12) + 六害(1/12)，且 +5/+4 与
    −7/−3.5 的量级不足以抵消 → 若直接累计，**每张命盘都会白拿约 2~3 分**。
    减去此期望后个人化项年均归零，整体口径才中性。
    """
    key = tuple(pillars) + (round(prof["ratio"], 4),)
    hit = _REFINE_BASELINE_CACHE.get(key)
    if hit is not None:
        return hit
    xi, ji = prof["xi"], prof["ji"]
    ys_w = 0.75 + min(1.0, abs(prof["ratio"] - 0.5) * 2.0) * 0.4
    tot = 0.0
    for d_gan, d_zhi in _jiazi_pairs():
        load = _daily_load(d_gan, d_zhi)
        zt, gt = _gan_zhi_terms(pillars, d_gan, d_zhi)
        tot += _xi_supply(load, xi, ji) * 9.0 * ys_w + zt * 0.9 + gt
    val = tot / 60.0
    _REFINE_BASELINE_CACHE[key] = val
    return val


def compute_eightchar(year, month, day, hour=None, lunar_mode=False):
    """按出生年月日（公历/农历）+ 可选 24h 小时排四柱。

    :return: {"pillars": [年柱, 月柱, 日柱, 时柱], "shengxiao": 年支生肖}
    """
    from lunar_python import Solar, Lunar
    # 日柱统一按当日 12 点排，避免 23 点子时换日歧义
    if lunar_mode:
        lunar = Lunar.fromYmdHms(int(year), int(month), int(day), 12, 0, 0)
    else:
        lunar = Solar.fromYmdHms(int(year), int(month), int(day), 12, 0, 0).getLunar()
    ec = lunar.getEightChar()
    pillars = [ec.getYear(), ec.getMonth(), ec.getDay(), ""]
    if hour is not None:
        if lunar_mode:
            lh = Lunar.fromYmdHms(int(year), int(month), int(day), int(hour), 0, 0)
        else:
            lh = Solar.fromYmdHms(int(year), int(month), int(day), int(hour), 0, 0).getLunar()
        pillars[3] = lh.getTimeInGanZhi()
    sx = ZHI_SHENGXIAO.get(pillars[0][-1], "") if pillars[0] else ""
    return {"pillars": pillars, "shengxiao": sx}


def bazi_day_report(bazi: dict, info: dict):
    """用户八字 vs 当日干支的推演（**子平法专业评分**，v1.9.16）。

    v1.9.16 改用「生肖分锚定 + 个人化修正」口径（用户指定）：
    **个人分 = 本命八字生肖在本日的生肖分 ± 10 分以内**，修正量来自子平法推演。

      ① **日主强弱**：四柱累计五行力量（天干按位置加权、地支按**藏干本气/中气/余气**
         比例折算，**月支权重最高 = 得令**）→ 帮身 vs 耗身 → 身强 / 身弱。
      ② **喜用神 / 忌神**：扶抑法 —— 身强喜克泄耗（官杀/食伤/财），身弱喜生扶（印/比劫）。
      ③ **流日契合度**：把流日「天干 + 地支藏干」折成对喜 / 忌的供输（**主项**），
         再在四柱上**逐柱加权**评定 合 / 冲 / 刑 / 害 / 三合 与天干五合相冲（次项）。
      ④ **锚定生肖分**：以 `analyze_zodiac_day(本命生肖)` 的生肖分为基准，叠加 ③ 的
         个人化项（已按 60 甲子期望去结构偏置）并经 `tanh` 压到 ±10 以内。

    :return: {"tags","score","text","tips","shengxiao","profile"} 或 None（八字无效）
    """
    pillars = (bazi or {}).get("pillars") or []
    if len(pillars) < 3 or not pillars[2] or len(pillars[2]) < 2:
        return None
    prof = day_master_profile(pillars)              # ① + ② 子平法底座
    u_gan, u_zhi = prof["ri_gan"], pillars[2][-1]
    u_wx = prof["ri_wx"]
    d_gan = info["day_ganzhi"][0]
    d_zhi = info["day_zhi"]
    d_wx = GAN_WUXING.get(d_gan)
    tags, tips = [], []

    # —— 日干 vs 今日天干（五合 / 相冲 / 五行生克）——
    if GAN_HE.get(u_gan) == d_gan:
        tags.append("干合")
        tips.append("你的日干%s与今日%s五合，缘分成事，宜签约合作、拜见贵人" % (u_gan, d_gan))
    elif (u_gan, d_gan) in GAN_CHONG_PAIRS:
        tags.append("干冲")
        tips.append("你的日干%s与今日%s相冲，易有口舌与变动，缓签约定、少争执" % (u_gan, d_gan))
    if u_wx and d_wx and u_wx != d_wx:
        if SHENG_SRC.get(u_wx) == d_wx:
            tags.append("今日生我")
            tips.append("今日%s生你的%s，得扶助滋养，宜学习求助、补给身心" % (d_wx, u_wx))
        elif BE_KE.get(u_wx) == d_wx:
            tags.append("今日克我")
            tips.append("今日%s克你的%s，压力偏大，防硬碰硬，稳字当头" % (d_wx, u_wx))
        elif SHENG_SRC.get(d_wx) == u_wx:
            tags.append("我生泄秀")
            tips.append("你的%s生今日%s，付出偏多，量力而行、忌大额投入" % (u_wx, d_wx))
        elif BE_KE.get(d_wx) == u_wx:
            tags.append("我克为财")
            tips.append("你的%s克今日%s，可控可取，宜推进实务、理财追款" % (u_wx, d_wx))
    elif u_wx and d_wx:
        tags.append("比和")
        tips.append("你的日主%s与今日%s同气，气场相投，宜顺势而为" % (u_wx, d_wx))

    # —— 用户日支 vs 今日地支 ——
    if LIU_HE.get(u_zhi) == d_zhi or LIU_HE.get(d_zhi) == u_zhi:
        tags.append("支六合")
        tips.append("你的日支%s与今日%s六合，人和运通，宜约会谈判、结盟协作" % (u_zhi, d_zhi))
    if CHONG.get(u_zhi) == d_zhi:
        tags.append("支六冲")
        tips.append("你的日支%s与今日%s六冲，行程易变、情绪起伏，大事缓议" % (u_zhi, d_zhi))
    if (u_zhi, d_zhi) in HAI or (d_zhi, u_zhi) in HAI:
        tags.append("支六害")
        tips.append("你的日支%s与今日%s六害，防小人暗扰与口舌是非" % (u_zhi, d_zhi))
    if (u_zhi, d_zhi) in ZHI_XING_PAIRS or (d_zhi, u_zhi) in ZHI_XING_PAIRS:
        tags.append("支相刑")
        tips.append("你的日支%s与今日%s相刑，摩擦易起，忍让为先、不宜争执" % (u_zhi, d_zhi))

    # —— 年支生肖 vs 今日地支（沿用生肖合冲口径）——
    y_sx = ZHI_SHENGXIAO.get(pillars[0][-1])
    if y_sx:
        y_zhi = SHENGXIAO_ZHI[y_sx]
        if LIU_HE.get(y_zhi) == d_zhi or LIU_HE.get(d_zhi) == y_zhi:
            tags.append("生肖六合")
            tips.append("你的生肖%s与今日六合，贵人运旺" % y_sx)
        if CHONG.get(y_zhi) == d_zhi:
            tags.append("生肖六冲")
            tips.append("你的生肖%s与今日六冲，谨慎出行、注意安全" % y_sx)
        g = next((gr for gr in SAN_HE_GROUPS if y_zhi in gr and d_zhi in gr), None)
        if g:
            tags.append("生肖三合")
            tips.append("你的生肖%s与今日三合%s，合力成事" % (y_sx, SAN_HE_NAME[g]))

    if not tags:
        tags.append("平")
        tips.append("八字与今日干支无刑合冲害，平常心度过，按部就班即可")

    # ---------- ③a 流日五行对「喜 / 忌」的供输（主项） ----------
    load = _daily_load(d_gan, d_zhi)                       # 流日天干 + 地支藏干
    xi, ji = prof["xi"], prof["ji"]
    ys_raw = 0.0
    for e, v in load.items():
        if e in xi:
            ys_raw += v
        elif e in ji:
            ys_raw -= v
    if ys_raw > 0.05:                   # 判定「得助 / 受制」用**原始**供输
        tags.insert(0, "用神得助")
        tips.append("今日%s之气助你的喜用（%s），气场顺遂，宜主动办事、把握机会"
                    % (d_gan + d_zhi, "".join(xi)))
    elif ys_raw < -0.05:
        tags.insert(0, "用神受制")
        tips.append("今日%s之气偏助忌神（%s），易有掣肘，宜守成、少做重大决策"
                    % (d_gan + d_zhi, "".join(ji)))
    ys = _xi_supply(load, xi, ji)       # 去偏后的契合度（身强 3 喜用 / 身弱 2 喜用已配平）
    # 身强 / 身弱越极端，用神越关键 → 权重 0.75 ~ 1.15
    ys_w = 0.75 + min(1.0, abs(prof["ratio"] - 0.5) * 2.0) * 0.4
    if len(tags) > 1:                                      # 用神标签已入场则摘掉无信息的「平」
        tags = [t for t in tags if t != "平"]

    # ---------- ③b 四柱逐柱加权：地支合冲刑害三合 / 天干五合相冲 ----------
    zhi_term, gan_term = _gan_zhi_terms(pillars, d_gan, d_zhi)

    # ---------- 流日十神（文案） ----------
    ss = shishen(u_gan, d_gan)
    tips.append("今日%s，对你的日主%s是「%s」" % (d_gan, u_gan, ss))

    # ---------- ④ 汇总：以「本命生肖分」为锚，个人化修正限定在 ±10 以内 ----------
    # v1.9.16（用户口径）：个人分 = 本命八字生肖在本日的生肖分 ＋ 个人化修正；
    # 修正项 = 用神五行契合 ＋ 逐柱干支关系，剪掉结构性正偏后经 tanh 压到 ±10 开区间。
    # 于是既有个人化差异，又保证与生肖分同量纲、整体中性、不偏离生肖分超过 10 分。
    anchor = info.get("fortune_score", 55)
    if y_sx:
        zrep = analyze_zodiac_day(info, y_sx)
        if zrep and isinstance(zrep.get("score"), int):
            anchor = zrep["score"]
    raw = ys * 9.0 * ys_w + zhi_term * 0.9 + gan_term - refine_baseline(pillars, prof)
    refine = 10.0 * math.tanh(raw / 12.0)
    score = max(5, min(98, int(round(anchor + refine))))

    strong_txt = "身强" if prof["strong"] else "身弱"
    wx_txt = ("%s命·%s" % (u_wx, strong_txt)) if u_wx else strong_txt
    text = "日主%s ｜ %s ｜ 今日%s·%s ｜ %s" % (
        pillars[2], wx_txt, d_gan + d_zhi, ss, "、".join(tags[:2]))
    return {"tags": tags, "score": score, "text": text, "tips": tips,
            "shengxiao": y_sx or "", "profile": prof}

"""电池包编码解析（GB/T 34014-2017 汽车动力蓄电池编码规则，24 位基本结构）。

段位结构（标准 表1/表2 基本结构，共 24 位；扩展结构 2"梯级利用代码"X25-X26 本期不支持）：
    X1-X3    厂商代码（大写字母/数字，行业管理部门统一分配）
    X4       产品类型代码：P=动力蓄电池包 M=蓄电池模块 C=单体蓄电池
    X5       电池类型代码（表3）：A=镍氢 B=磷酸铁锂 C=锰酸锂 D=钴酸锂
             E=三元材料 F=超级电容器 G=钛酸锂 Z=其他
    X6-X7    规格代码（企业自定义并备案）
    X8-X14   追溯信息代码（7 位，企业自定义；新产品必填）
    X15-X17  生产日期代码：X15 年份（表4，30 年循环）、X16 月份（十六进制）、
             X17 自然日（表5），如 7AA = 2017-10-10
    X18-X24  序列号（7 位十进制数字，当日顺序号）

标准示例：101PE052011A117AA0000100
    = 厂商101 / 电池包P / 三元E / 规格05 / 追溯2011A11 / 2017-10-10 / 序列0000100

校验策略（需求 §18.2：只预警不禁止）：结构或码表不符 → WARNING，不阻断确认流程。
"""
import re
from datetime import date

CODE_LENGTH = 24
_CHARSET = re.compile(r"^[A-Z0-9]{24}$")

PRODUCT_TYPES = {"P": "动力蓄电池包", "M": "蓄电池模块", "C": "单体蓄电池"}

BATTERY_TYPES = {
    "A": "镍氢电池", "B": "磷酸铁锂电池", "C": "锰酸锂电池", "D": "钴酸锂电池",
    "E": "三元材料电池", "F": "超级电容器", "G": "钛酸锂电池", "Z": "其他",
}

# 表4 生产年份代码：2011 起 30 年循环（跳过 I/O/Q/U 等易混淆字母）
YEAR_SEQ = "123456789ABCDEFGHJKLMNPRSTVWXY"
# 表5 生产自然日代码：1-30 与年份同序，31 用 "0"
DAY_SEQ = "123456789ABCDEFGHJKLMNPRSTVWXY0"
# 月份：十六进制数值（1-9、A=10、B=11、C=12）
MONTH_SEQ = "123456789ABC"


def _decode_year(char: str) -> int | None:
    """年份码 → 公历年。30 年循环，取距当前年最近的一轮。"""
    if char not in YEAR_SEQ:
        return None
    base = 2011 + YEAR_SEQ.index(char)
    current = date.today().year
    cycle = round((current - base) / 30)
    return base + 30 * cycle


def parse_pack_code(code: str | None) -> dict | None:
    """解析 24 位国标编码。结构不符（长度/字符集）返回 None。

    各码表段无法解码时对应字段为 None，由校验层决定预警文案。
    """
    if not code:
        return None
    c = code.strip().upper()
    if not _CHARSET.match(c):
        return None

    year = _decode_year(c[14])
    month = MONTH_SEQ.index(c[15]) + 1 if c[15] in MONTH_SEQ else None
    day = DAY_SEQ.index(c[16]) + 1 if c[16] in DAY_SEQ else None
    production_date = None
    if year and month and day:
        try:
            production_date = date(year, month, day).isoformat()
        except ValueError:
            production_date = None

    serial = c[17:24]
    return {
        "manufacturerCode": c[0:3],
        "productType": c[3],
        "productTypeName": PRODUCT_TYPES.get(c[3], "未知类型"),
        "batteryTypeCode": c[4],
        "batteryTypeName": BATTERY_TYPES.get(c[4], "未登记体系"),
        "specCode": c[5:7],
        "traceCode": c[7:14],
        "productionDate": production_date,
        "serialNo": serial,
    }


def validate_pack_code(value: str) -> tuple[str, str | None]:
    """packCode 字段校验（validation.py kind=code 专用）。只预警不阻断。"""
    c = value.strip().upper()
    if len(c) != CODE_LENGTH or not _CHARSET.match(c):
        return "WARNING", f"非 {CODE_LENGTH} 位国标编码（GB/T 34014），请人工核对"
    parsed = parse_pack_code(c)
    assert parsed is not None
    if parsed["productType"] not in PRODUCT_TYPES:
        return "WARNING", f"产品类型代码 {parsed['productType']} 无效（应为 P/M/C）"
    if parsed["productType"] != "P":
        return "WARNING", f"编码产品类型为{parsed['productTypeName']}，非动力蓄电池包"
    if parsed["batteryTypeCode"] not in BATTERY_TYPES:
        return "WARNING", f"电池类型代码 {parsed['batteryTypeCode']} 未登记（GB/T 34014 表3）"
    if parsed["productionDate"] is None:
        return "WARNING", "生产日期代码无法解析（GB/T 34014 表4/表5），请人工核对"
    if not parsed["serialNo"].isdigit():
        return "WARNING", "序列号段应为 7 位十进制数字"
    return "VALID", None

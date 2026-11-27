"""铭牌字段定义与轻量校验规则（需求 §18.2、附录 A；配置驱动、可解释）。"""
import re
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class FieldDef:
    code: str
    name: str
    required: bool
    max_length: int
    kind: str = "text"  # text | code | date | numeric


FIELD_DEFS: list[FieldDef] = [
    FieldDef("packCode", "电池包编码", True, 64, "code"),
    FieldDef("manufacturer", "制造商", True, 128),
    FieldDef("packModel", "电池包型号", True, 128),
    FieldDef("nominalVoltage", "标称电压", False, 32, "numeric"),
    FieldDef("ratedCapacity", "额定容量", False, 32, "numeric"),
    FieldDef("ratedEnergy", "额定能量", False, 32, "numeric"),
    FieldDef("productionDate", "生产日期", False, 32, "date"),
    FieldDef("batteryChemistry", "电池类型", False, 64),
]

FIELD_DEF_MAP = {f.code: f for f in FIELD_DEFS}
FIELD_ORDER = {f.code: i for i, f in enumerate(FIELD_DEFS)}

_DATE_PATTERNS = [
    re.compile(r"^\d{4}-\d{2}-\d{2}$"),
    re.compile(r"^\d{4}/\d{2}/\d{2}$"),
    re.compile(r"^\d{4}-\d{2}$"),
    re.compile(r"^\d{4}$"),
]
_NUMERIC_WITH_UNIT = re.compile(r"^\d+(\.\d+)?\s*[a-zA-ZμΩ°/·]*$")


def validate_value(field_code: str, value: str | None) -> tuple[str, str | None]:
    """返回 (validationStatus, message)。只预警不擅自改值（需求 §18.2）。"""
    fdef = FIELD_DEF_MAP.get(field_code)
    if fdef is None:
        return "VALID", None
    if value is None or value.strip() == "":
        if fdef.required:
            return "MISSING", "必填字段未确认"
        return "MISSING", None

    value = value.strip()
    if len(value) > fdef.max_length:
        return "INVALID", f"超过最大长度 {fdef.max_length}"

    if fdef.kind == "date" and not any(p.match(value) for p in _DATE_PATTERNS):
        return "WARNING", "日期格式无法解析，保留原值"
    if fdef.kind == "numeric" and not _NUMERIC_WITH_UNIT.match(value):
        return "WARNING", "数值与单位无法拆分，保留原值"
    if fdef.kind == "code":
        from app.domain.ocr.packcode import validate_pack_code
        return validate_pack_code(value)
    if fdef.kind == "date":
        try:
            if len(value) == 10:
                date.fromisoformat(value.replace("/", "-"))
        except ValueError:
            return "WARNING", "日期不合理，保留原值"
    return "VALID", None

"""阿里云百炼 Qwen-VL-OCR 适配器（路线 B：VLM 端到端结构化抽取，ADR-15）。

设计要点：
- OpenAI 兼容接口（{base_url}/chat/completions），铭牌照片 base64 内联上传——
  MinIO 为私有桶，不出临时 URL，照片仅在请求体内传输；
- 提示词固化字段 schema（validation.FIELD_DEFS 中文名 + 抽取提示），
  要求严格 JSON 输出，跳过各厂家铭牌版式差异；
- 送审前压缩图片（长边 2048 / JPEG q85）：控制时延、费用与 API 图片规格限制；
- 输出护栏：packCode 等字段仍走 validation 段位校验（§18.2），
  VLM 幻觉值不会直接变成有效字段，低质结果由人工复核兜底（§19）；
- 超时/网络/HTTP 非 200 → 抛 OcrError（service 按 OCR_MAX_RETRY 自动重试）；
  输出无法解析为 JSON → 返回 FAILED + rawText 留痕（转人工录入，不盲目重试）。
"""
import base64
import io
import json
import re
import time

import httpx

from app.core.config import get_settings
from app.domain.ocr.adapters.base import OcrError, OcrFieldResult, OcrResult
from app.domain.ocr.validation import FIELD_DEF_MAP

# 字段抽取提示：告诉模型每个字段在铭牌上的语义，与厂家版式无关
_FIELD_HINTS = {
    "packCode": (
        "电池包编码/产品编码/追溯编码（GB/T 34014 国标编码），特征：恰好 24 位连续"
        "字母数字。注意与'产品型号/规格型号'区分——型号通常较短（10 位上下）且含连字符；"
        "编码是铭牌上最长的那串字母数字。若找不到恰好 24 位的编码则输出 null，"
        "不要用型号或其他编号顶替"
    ),
    "manufacturer": "制造商/生产厂商/企业名称全称",
    "packModel": "电池包型号/产品型号/规格型号（不是 24 位编码）",
    "nominalVoltage": "标称电压/额定电压，保留原始数值与单位（如 355.2V）",
    "ratedCapacity": "额定容量，保留原始数值与单位（如 150Ah）",
    "ratedEnergy": "额定能量，保留原始数值与单位（如 53.3kWh）",
    "productionDate": "生产日期，优先输出 YYYY-MM-DD；铭牌仅有年月时输出 YYYY-MM",
    "batteryChemistry": "电池类型/化学体系（如 磷酸铁锂、三元锂、锰酸锂）",
}

_MAX_EDGE = 2048          # 送审图片长边上限
_MAX_RAW_TEXT = 4000      # rawText 留痕长度上限
# 国标编码候选：恰好 24 位字母数字，且前后不得再连字母数字（防从更长串中截错）
_PACK_CODE_TOKEN = re.compile(r"(?<![A-Z0-9])[A-Z0-9]{24}(?![A-Z0-9])")


def _rescue_pack_code(fields: list[OcrFieldResult],
                      raw_text: str | None) -> list[OcrFieldResult]:
    """确定性编码矫正：模型把"产品型号"误填进 packCode 是 VLM 高频错误。

    仅当模型给出的 packCode 不是 24 位（或缺失），且 rawText 中存在**唯一**
    24 位字母数字候选时才矫正；候选不唯一则保持原样，交国标校验 WARNING +
    人工复核兜底（§18.2 只预警不擅自改值的原则由"候选唯一"约束守住）。
    """
    if not raw_text:
        return fields
    current = next((f for f in fields if f.fieldCode == "packCode"), None)
    if current is not None and current.rawValue \
            and re.fullmatch(r"[A-Z0-9]{24}", current.rawValue.strip()):
        return fields  # 模型给出的编码格式正确，不动
    candidates = set(_PACK_CODE_TOKEN.findall(raw_text.upper().replace(" ", "")))
    if len(candidates) != 1:
        return fields
    rescued = candidates.pop()
    if current is not None:
        current.rawValue = rescued
    else:
        fields.insert(0, OcrFieldResult(fieldCode="packCode", rawValue=rescued,
                                        confidence=None))
    return fields


def _prepare_image(image_bytes: bytes) -> str:
    """压缩并编码为 data URL（控制时延/费用，兼容 API 图片规格限制）。"""
    from PIL import Image
    img = Image.open(io.BytesIO(image_bytes))
    if img.mode != "RGB":
        img = img.convert("RGB")
    img.thumbnail((_MAX_EDGE, _MAX_EDGE))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def _build_prompt(field_codes: list[str]) -> str:
    lines = []
    for code in field_codes:
        fdef = FIELD_DEF_MAP.get(code)
        if fdef is None:
            continue
        hint = _FIELD_HINTS.get(code, fdef.name)
        lines.append(f'- "{code}"：{fdef.name}。{hint}')
    fields_doc = "\n".join(lines)
    return (
        "你是退役电池包铭牌信息抽取引擎。阅读铭牌照片，抽取指定字段。\n\n"
        "只输出一个 JSON 对象（不要 Markdown 代码围栏、不要任何解释文字），结构：\n"
        '{"rawText": "<铭牌上的全部文字，保持原有换行>", "fields": {"<字段code>": "<值>"}}\n\n'
        f"需要抽取的字段：\n{fields_doc}\n\n"
        "要求：\n"
        "1. 字段在铭牌上找不到时输出 null，不要猜测编造；\n"
        "2. 数值字段保留原始文本与单位，不要换算或补全；\n"
        "3. 铭牌可能反光、倾斜或部分遮挡，尽力辨认；确实无法辨认的字段输出 null。"
    )


def _extract_content(body: dict) -> str:
    content = body["choices"][0]["message"]["content"]
    if isinstance(content, list):  # 兼容分段返回
        content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
    return content or ""


def _parse_fields(content: str, field_codes: list[str]) -> tuple[str | None, list[OcrFieldResult]] | None:
    """解析模型输出。返回 (rawText, fields)；无法解析返回 None。"""
    text = content.strip()
    fence = re.match(r"^```(?:json)?\s*([\s\S]*?)\s*```$", text)
    if fence:
        text = fence.group(1)
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    fields_obj = data.get("fields") if isinstance(data.get("fields"), dict) else data
    raw_text = data.get("rawText")
    raw_text = str(raw_text)[:_MAX_RAW_TEXT] if raw_text else None

    fields = []
    for code in field_codes:
        value = fields_obj.get(code)
        if value is None or str(value).strip() == "":
            continue
        # VLM 不输出逐字段置信度，置 None；可信度由 validation 校验状态表达
        fields.append(OcrFieldResult(fieldCode=code, rawValue=str(value).strip(),
                                     confidence=None))
    return raw_text, fields


class QwenVlOcrAdapter:
    engine_code = "QWEN_VL"

    def __init__(self, api_key: str | None = None, model: str | None = None):
        """api_key/model 为测试台单次覆盖（不持久化）；为空则取环境配置。"""
        self._api_key = api_key
        self._model = model

    def recognize(self, image_bytes: bytes, field_codes: list[str]) -> OcrResult:
        settings = get_settings()
        api_key = self._api_key or settings.qwen_api_key
        model = self._model or settings.qwen_vl_model
        if not api_key:
            raise OcrError("QWEN_API_KEY 未配置，无法调用阿里云百炼 OCR 服务")

        started = time.monotonic()
        payload = {
            "model": model,
            "temperature": 0,
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "image_url",
                     "image_url": {"url": _prepare_image(image_bytes)}},
                    {"type": "text", "text": _build_prompt(field_codes)},
                ],
            }],
        }
        url = f"{settings.qwen_base_url.rstrip('/')}/chat/completions"
        try:
            resp = httpx.post(url, json=payload, timeout=settings.ocr_timeout_seconds,
                              headers={"Authorization": f"Bearer {api_key}"})
        except httpx.HTTPError as exc:
            raise OcrError(f"Qwen-VL 服务调用失败: {exc}") from exc
        if resp.status_code != 200:
            raise OcrError(f"Qwen-VL 服务返回 HTTP {resp.status_code}: {resp.text[:200]}")

        try:
            body = resp.json()
            content = _extract_content(body)
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise OcrError(f"Qwen-VL 响应格式异常: {exc}") from exc

        duration = int((time.monotonic() - started) * 1000)
        engine_version = body.get("model") or model

        parsed = _parse_fields(content, field_codes)
        if parsed is None:
            # 输出不可解析：留痕原文，走 OCR_NO_RESULT → 人工录入（重试无意义）
            return OcrResult(status="FAILED", rawText=content[:_MAX_RAW_TEXT] or None,
                             fields=[], engineCode=self.engine_code,
                             engineVersion=engine_version, durationMs=duration,
                             errorCode="OCR_OUTPUT_UNPARSEABLE",
                             errorMessage="模型输出非 JSON，转人工录入")
        raw_text, fields = parsed
        if "packCode" in field_codes:
            fields = _rescue_pack_code(fields, raw_text or content)
        return OcrResult(
            status="SUCCEEDED" if fields else "FAILED",
            rawText=raw_text or content[:_MAX_RAW_TEXT] or None,
            confidence=None,
            fields=fields,
            engineCode=self.engine_code,
            engineVersion=engine_version,
            durationMs=duration,
        )

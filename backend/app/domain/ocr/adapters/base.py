"""OCR 适配器协议（需求 §19；架构 §4.4）。

业务层只依赖 OcrAdapter 协议与 OcrResult 结构，不绑定任何厂商返回格式。
"""
from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class OcrFieldResult:
    fieldCode: str
    rawValue: str | None
    confidence: float | None = None


@dataclass
class OcrResult:
    status: str                       # SUCCEEDED | PARTIAL | FAILED
    rawText: str | None = None
    confidence: float | None = None
    fields: list[OcrFieldResult] = field(default_factory=list)
    engineCode: str = "UNKNOWN"
    engineVersion: str | None = None
    durationMs: int = 0
    errorCode: str | None = None
    errorMessage: str | None = None


class OcrError(Exception):
    """OCR 引擎调用失败（服务不可用/超时），可重试。"""


class OcrAdapter(Protocol):
    engine_code: str

    def recognize(self, image_bytes: bytes, field_codes: list[str]) -> OcrResult:
        ...


def get_adapter() -> OcrAdapter:
    from app.core.config import get_settings
    engine = get_settings().ocr_engine.upper()
    if engine == "MOCK":
        from app.domain.ocr.adapters.mock import MockOcrAdapter
        return MockOcrAdapter()
    if engine == "QWEN_VL":
        from app.domain.ocr.adapters.qwen_vl import QwenVlOcrAdapter
        return QwenVlOcrAdapter()
    raise ValueError(f"未实现的 OCR 引擎: {engine}")  # PADDLE 等本地引擎按需扩展

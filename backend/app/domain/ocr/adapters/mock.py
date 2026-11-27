"""模拟 OCR 适配器（需求 §19.3：必须明确标识 DEMO_OCR，不得伪装真实结果）。

输出确定性结果（由铭牌照片内容哈希派生），便于联调与验收复现。
电池包编码故意给低置信度，用于验证复核页高亮（需求 §OCR-05）。

演示数据钩子（仅 Demo 用，seed_demo_data.py 依赖）：
- 铭牌图字节含 b"DEMO_OCR_EMPTY" → 返回空结果（走 OCR_NO_RESULT → 人工录入）
- 铭牌图字节含 b"DEMO_OCR_ERROR" → 抛 OcrError（走重试 → FAILED，可点重试）
"""
import hashlib
import time

from app.domain.ocr.adapters.base import OcrError, OcrFieldResult, OcrResult

_MOCK_VALUES = {
    "manufacturer": "示例电池制造商有限公司",
    "packModel": "BP-EV-100",
    "nominalVoltage": "355.2V",
    "ratedCapacity": "150Ah",
    "ratedEnergy": "53.3kWh",
    "productionDate": "2026-10-15",
    "batteryChemistry": "磷酸铁锂",
}


class MockOcrAdapter:
    engine_code = "DEMO_OCR"

    def recognize(self, image_bytes: bytes, field_codes: list[str]) -> OcrResult:
        started = time.monotonic()
        if b"DEMO_OCR_ERROR" in image_bytes:
            raise OcrError("演示钩子：模拟 OCR 服务不可用")
        if b"DEMO_OCR_EMPTY" in image_bytes:
            return OcrResult(status="FAILED", rawText=None, fields=[],
                             engineCode=self.engine_code, engineVersion="0.1",
                             durationMs=int((time.monotonic() - started) * 1000))
        digest = hashlib.sha256(image_bytes).hexdigest().upper()
        # 生成 24 位国标编码（GB/T 34014）：厂商DEM / 包P / 磷酸铁锂B / 规格01 /
        # 追溯7位 / 生产日期3位码（2026=G，月十六进制，日表5）/ 序列号7位十进制
        from app.domain.ocr.packcode import DAY_SEQ, MONTH_SEQ, YEAR_SEQ
        month = MONTH_SEQ[int(digest[0:2], 16) % 12]
        day = DAY_SEQ[int(digest[2:4], 16) % 31]
        year_code = YEAR_SEQ[(2026 - 2011) % 30]
        serial = f"{int(digest[11:17], 16) % 10_000_000:07d}"
        pack_code = f"DEMPB01{digest[4:11]}{year_code}{month}{day}{serial}"
        values = {"packCode": pack_code, **_MOCK_VALUES}

        fields = []
        for code in field_codes:
            value = values.get(code)
            if value is None:
                continue
            confidence = 0.72 if code == "packCode" else 0.93
            fields.append(OcrFieldResult(fieldCode=code, rawValue=value,
                                         confidence=confidence))

        duration = int((time.monotonic() - started) * 1000)
        return OcrResult(
            status="SUCCEEDED" if fields else "FAILED",
            rawText=" ".join(f"{f.fieldCode}:{f.rawValue}" for f in fields),
            confidence=0.86,
            fields=fields,
            engineCode=self.engine_code,
            engineVersion="0.1",
            durationMs=duration,
        )

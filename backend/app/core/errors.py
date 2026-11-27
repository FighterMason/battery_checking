"""统一错误码与业务异常（需求 §15；架构 §5.3：code 稳定，message 可优化）。"""
from typing import Any


class BizError(Exception):
    def __init__(self, code: str, message: str, http_status: int = 400,
                 retryable: bool = False, details: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status
        self.retryable = retryable
        self.details = details


# ---- 通用（需求 §15.1） ----
def validation_error(message: str, details: dict | None = None) -> BizError:
    return BizError("VALIDATION_ERROR", message, 400, False, details)

def unauthenticated(message: str = "未认证或凭证失效") -> BizError:
    return BizError("UNAUTHENTICATED", message, 401)

def permission_denied(message: str = "无操作权限") -> BizError:
    return BizError("PERMISSION_DENIED", message, 403)

def resource_not_found(message: str = "资源不存在") -> BizError:
    return BizError("RESOURCE_NOT_FOUND", message, 404)

def idempotency_key_conflict() -> BizError:
    return BizError("IDEMPOTENCY_KEY_CONFLICT", "相同幂等键对应不同请求内容", 409)

def request_in_progress() -> BizError:
    return BizError("REQUEST_IN_PROGRESS", "相同请求正在处理中，请稍后查询", 409, True)

def payload_too_large(message: str = "文件或请求体超限") -> BizError:
    return BizError("PAYLOAD_TOO_LARGE", message, 413)

def business_validation_failed(code: str, message: str, details: dict | None = None) -> BizError:
    return BizError(code, message, 422, False, details)

def internal_error(message: str = "服务内部错误") -> BizError:
    return BizError("INTERNAL_ERROR", message, 500, True)


# ---- 任务与机器人（需求 §15.2） ----
def robot_disabled() -> BizError:
    return BizError("ROBOT_DISABLED", "设备已停用", 403)

def task_not_found() -> BizError:
    return BizError("TASK_NOT_FOUND", "任务不存在", 404)

def task_status_conflict(message: str = "当前状态不允许该操作") -> BizError:
    return BizError("TASK_STATUS_CONFLICT", message, 409)

def task_already_completed() -> BizError:
    return BizError("TASK_ALREADY_COMPLETED", "任务已签发，不能取消或继续上传", 409)

def task_cancelled() -> BizError:
    return BizError("TASK_CANCELLED", "任务已取消", 409)

def retake_limit_exceeded() -> BizError:
    return BizError("RETAKE_LIMIT_EXCEEDED", "超过最大补拍轮次，转人工处理", 409)

def capture_round_mismatch(expected: int, actual: int) -> BizError:
    return BizError("CAPTURE_ROUND_MISMATCH", "拍摄轮次不一致",
                    409, True, {"expected": expected, "actual": actual})


# ---- 照片（需求 §15.3） ----
def unsupported_image_type() -> BizError:
    return BizError("UNSUPPORTED_IMAGE_TYPE", "不支持的图片格式", 422)

def image_too_large(limit_mb: int) -> BizError:
    return BizError("IMAGE_TOO_LARGE", f"图片超过大小限制（{limit_mb}MB）", 413)

def image_file_corrupted() -> BizError:
    return BizError("IMAGE_FILE_CORRUPTED", "文件无法解码或已损坏", 422)

def checksum_mismatch() -> BizError:
    return BizError("CHECKSUM_MISMATCH", "照片校验不一致，请重新上传", 422, True)

def image_version_conflict() -> BizError:
    return BizError("IMAGE_VERSION_CONFLICT", "同一版本键对应不同文件，请增加 attemptNo", 409)

def resolution_too_low(min_w: int, min_h: int) -> BizError:
    return BizError("RESOLUTION_TOO_LOW", f"分辨率不足（要求不低于 {min_w}x{min_h}）", 422)

def image_storage_failed() -> BizError:
    return BizError("IMAGE_STORAGE_FAILED", "服务端文件保存失败", 500, True)


# ---- OCR 与报告（需求 §15.4） ----
def ocr_service_unavailable() -> BizError:
    return BizError("OCR_SERVICE_UNAVAILABLE", "OCR 服务不可用", 503, True)

def required_field_missing(fields: list[str]) -> BizError:
    return BizError("REQUIRED_FIELD_MISSING", "必填字段未确认",
                    422, False, {"fields": fields})

def field_validation_failed(message: str, details: dict | None = None) -> BizError:
    return BizError("FIELD_VALIDATION_FAILED", message, 422, False, details)

def report_data_stale() -> BizError:
    return BizError("REPORT_DATA_STALE", "报告快照落后于确认数据，请重新生成草稿", 409)

def report_status_conflict(message: str = "当前报告状态不允许操作") -> BizError:
    return BizError("REPORT_STATUS_CONFLICT", message, 409)

def report_generation_failed(message: str = "PDF 生成失败") -> BizError:
    return BizError("REPORT_GENERATION_FAILED", message, 500, True)

def report_already_issued() -> BizError:
    return BizError("REPORT_ALREADY_ISSUED", "报告已签发，禁止修改", 409)

"""应用配置：全部环境差异经环境变量注入（架构 §10.3）。"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "demo"
    app_port: int = 8000

    jwt_secret: str = "dev-secret-change-me"
    jwt_expires_seconds: int = 7200
    admin_initial_password: str = "Admin@123456"

    database_url: str = "sqlite:///./dev.db"

    storage_backend: str = "local"  # s3 | local
    local_storage_dir: str = "./storage"
    s3_endpoint: str = "http://localhost:9000"
    s3_bucket: str = "battery-demo"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"

    image_max_size_mb: int = 20
    image_allowed_formats: str = "JPEG,PNG"
    image_min_width: int = 640
    image_min_height: int = 480

    required_shots: str = "TOP,BOTTOM,FRONT,REAR,LEFT,RIGHT,NAMEPLATE"
    max_retake_rounds: int = 3

    ocr_engine: str = "MOCK"  # MOCK | QWEN_VL（PADDLE 预留）
    ocr_max_retry: int = 3
    ocr_timeout_seconds: int = 30

    # 阿里云百炼 Qwen-VL-OCR（OCR_ENGINE=QWEN_VL 时必填 qwen_api_key，ADR-15）
    qwen_api_key: str = ""
    qwen_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    qwen_vl_model: str = "qwen-vl-ocr"

    page_size_default: int = 20
    page_size_max: int = 100

    heartbeat_interval_seconds: int = 30
    heartbeat_offline_multiplier: int = 3

    worker_inline: bool = False  # 测试模式：任务入队即同步执行

    template_code: str = "INBOUND_REPORT"
    template_version: str = "TPL-1.1"

    @property
    def allowed_format_list(self) -> list[str]:
        return [f.strip().upper() for f in self.image_allowed_formats.split(",") if f.strip()]

    @property
    def required_shot_list(self) -> list[str]:
        return [s.strip().upper() for s in self.required_shots.split(",") if s.strip()]

    @property
    def image_max_size_bytes(self) -> int:
        return self.image_max_size_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()

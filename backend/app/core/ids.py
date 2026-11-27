"""ID 生成：前缀 + 日期 + 随机数字，全局唯一、可读、字符串传输（需求 §12.1）。"""
import secrets
from datetime import datetime


def new_id(prefix: str) -> str:
    return f"{prefix}{datetime.now():%Y%m%d}{secrets.randbelow(10**8):08d}"

"""后台队列入队时机（防竞态丢任务回归测试）。

缺陷背景：请求线程在事务提交前入队，消费线程立即取到任务并用新会话
读取，看到未提交的旧状态（CAPTURING）而静默丢弃，任务永久卡在
IMAGES_ACCEPTED。修复后：携带 db 入队延迟到 after_commit 才生效。
"""
import pytest

from app.core.config import get_settings
from app.infra.db import SessionLocal
from app.worker import queue as worker_queue


@pytest.fixture
def non_inline(monkeypatch):
    monkeypatch.setenv("WORKER_INLINE", "false")
    get_settings.cache_clear()
    _drain()
    yield
    _drain()
    get_settings.cache_clear()


def _drain():
    while True:
        try:
            worker_queue._jobs.get_nowait()
        except worker_queue.queue.Empty:
            return


def test_enqueue_visible_only_after_commit(non_inline):
    db = SessionLocal()
    try:
        db.begin()
        worker_queue.enqueue("ocr", {"taskId": "T-COMMIT"}, db=db)
        assert worker_queue._jobs.empty()  # 提交前消费线程不可见
        db.commit()
        assert worker_queue._jobs.get_nowait() == ("ocr", {"taskId": "T-COMMIT"})
    finally:
        db.close()


def test_enqueue_dropped_on_rollback(non_inline):
    db = SessionLocal()
    try:
        db.begin()
        worker_queue.enqueue("ocr", {"taskId": "T-ROLLBACK"}, db=db)
        db.rollback()
        assert worker_queue._jobs.empty()
    finally:
        db.close()


def test_enqueue_without_transaction_is_immediate(non_inline):
    db = SessionLocal()
    try:
        worker_queue.enqueue("ocr", {"taskId": "T-NOTX"}, db=db)
        assert worker_queue._jobs.get_nowait() == ("ocr", {"taskId": "T-NOTX"})
    finally:
        db.close()


def test_multiple_jobs_flush_in_order(non_inline):
    db = SessionLocal()
    try:
        db.begin()
        worker_queue.enqueue("ocr", {"taskId": "T-1"}, db=db)
        worker_queue.enqueue("ocr", {"taskId": "T-2", "retry": 1}, db=db)
        assert worker_queue._jobs.empty()
        db.commit()
        assert worker_queue._jobs.get_nowait()[1]["taskId"] == "T-1"
        assert worker_queue._jobs.get_nowait()[1]["taskId"] == "T-2"
    finally:
        db.close()

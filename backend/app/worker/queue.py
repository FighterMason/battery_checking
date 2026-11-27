"""进程内后台任务队列（架构 §4.7）。

Demo 不引入消息队列 broker：任务入内存队列由后台线程消费；
持久化状态在业务表（ocr_run 等），重启由 recovery 扫描恢复。
测试模式（WORKER_INLINE=true）入队即同步执行。
"""
import logging
import queue
import threading

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_jobs: "queue.Queue[tuple[str, dict]]" = queue.Queue()
_thread: threading.Thread | None = None
_stop = threading.Event()


def _dispatch(kind: str, payload: dict) -> None:
    if kind == "ocr":
        from app.domain.ocr.service import execute_ocr
        execute_ocr(payload["taskId"], payload.get("retry", 0))
    else:
        logger.warning("未知任务类型: %s", kind)


def _dispatch_inline(kind: str, payload: dict, db) -> None:
    """内联模式：优先复用调用方会话（同一事务，保证未提交数据可见）。"""
    if kind == "ocr":
        from app.domain.ocr.service import execute_ocr, execute_ocr_in_session
        if db is not None:
            execute_ocr_in_session(db, payload["taskId"], payload.get("retry", 0))
        else:
            execute_ocr(payload["taskId"], payload.get("retry", 0))
    else:
        logger.warning("未知任务类型: %s", kind)


def _loop() -> None:
    while not _stop.is_set():
        try:
            kind, payload = _jobs.get(timeout=1)
        except queue.Empty:
            continue
        try:
            _dispatch(kind, payload)
        except Exception:
            logger.exception("后台任务执行失败: %s %s", kind, payload)


def enqueue(kind: str, payload: dict, db=None) -> None:
    if get_settings().worker_inline:
        _dispatch_inline(kind, payload, db)
        return
    _jobs.put((kind, payload))


def start_worker() -> None:
    global _thread
    if _thread is not None:
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="bg-worker", daemon=True)
    _thread.start()


def stop_worker() -> None:
    global _thread
    _stop.set()
    if _thread:
        _thread.join(timeout=3)
        _thread = None

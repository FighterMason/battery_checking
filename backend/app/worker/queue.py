"""进程内后台任务队列（架构 §4.7）。

Demo 不引入消息队列 broker：任务入内存队列由后台线程消费；
持久化状态在业务表（ocr_run 等），重启由 recovery 扫描恢复。
测试模式（WORKER_INLINE=true）入队即同步执行。

事务一致性（防竞态丢任务）：携带 db 入队时，任务挂到会话上，
**事务提交成功后**（after_commit）才进入队列，回滚则丢弃。
否则消费线程用新会话几乎立即取到任务，而请求事务尚未提交，
读到的是旧状态（如 CAPTURING），按"状态不符"静默丢弃，任务永久丢失。
"""
import logging
import queue
import threading

from sqlalchemy import event

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_jobs: "queue.Queue[tuple[str, dict]]" = queue.Queue()
_thread: threading.Thread | None = None
_stop = threading.Event()

_PENDING_KEY = "worker.pending_jobs"
_HOOK_KEY = "worker.jobs_hook_registered"


def _flush_pending(session) -> None:
    for kind, payload in session.info.pop(_PENDING_KEY, []):
        _jobs.put((kind, payload))


def _drop_pending(session) -> None:
    session.info.pop(_PENDING_KEY, None)


def _register_commit_hooks(db) -> None:
    if db.info.get(_HOOK_KEY):
        return
    db.info[_HOOK_KEY] = True
    event.listen(db, "after_commit", _flush_pending)
    event.listen(db, "after_rollback", _drop_pending)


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
    if db is None or not db.in_transaction():
        # 无未提交状态可等待（无事务即无脏数据），直接入队
        _jobs.put((kind, payload))
        return
    db.info.setdefault(_PENDING_KEY, []).append((kind, payload))
    _register_commit_hooks(db)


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

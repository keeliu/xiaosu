"""后台任务执行器：导入等长任务由受控线程池执行；定时调度委托 governance.execute_due_jobs。"""
from __future__ import annotations

import logging
import threading
from concurrent.futures import Future, ThreadPoolExecutor

from .config import get_settings

logger = logging.getLogger("xiaosu.tasks")

_executor: ThreadPoolExecutor | None = None
_executor_lock = threading.Lock()
_scheduler_thread: threading.Thread | None = None
_scheduler_stop = threading.Event()


def get_executor() -> ThreadPoolExecutor:
    global _executor
    if _executor is None:
        with _executor_lock:
            if _executor is None:
                settings = get_settings()
                _executor = ThreadPoolExecutor(max_workers=settings.job_concurrency, thread_name_prefix="xiaosu-job")
    return _executor


def submit_background(fn, *args, **kwargs) -> Future:
    """提交后台任务；调用方应确保 fn 自己管理 DB session 并捕获/记录异常。"""
    settings = get_settings()
    if settings.job_backend == "inline":
        future: Future = Future()
        try:
            future.set_result(fn(*args, **kwargs))
        except Exception as exc:  # noqa: BLE001
            future.set_exception(exc)
        return future
    return get_executor().submit(fn, *args, **kwargs)


def shutdown_job_runner(wait: bool = True) -> None:
    global _executor
    with _executor_lock:
        if _executor is not None:
            _executor.shutdown(wait=wait, cancel_futures=False)
            _executor = None


def start_scheduler() -> None:
    global _scheduler_thread
    settings = get_settings()
    if not settings.scheduler_enabled or _scheduler_thread is not None:
        return
    _scheduler_stop.clear()

    def _loop():
        while not _scheduler_stop.is_set():
            try:
                from .services.governance import execute_due_jobs

                execute_due_jobs()
            except Exception:  # noqa: BLE001
                logger.exception("定时任务扫描失败")
            _scheduler_stop.wait(30)

    _scheduler_thread = threading.Thread(target=_loop, name="xiaosu-scheduler", daemon=True)
    _scheduler_thread.start()


def stop_scheduler() -> None:
    global _scheduler_thread
    _scheduler_stop.set()
    if _scheduler_thread is not None:
        _scheduler_thread.join(timeout=2)
        _scheduler_thread = None

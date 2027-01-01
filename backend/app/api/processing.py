"""Per-worker admission and bounded CPU execution for untrusted requests."""
import asyncio
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore, Lock
from time import monotonic
from typing import Callable, TypeVar

from fastapi import HTTPException

T = TypeVar("T")


class WorkPool:
    def __init__(self, name: str, workers: int, waiting: int):
        self.slots = BoundedSemaphore(workers + waiting)
        self.executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix=name)

    def reserve(self) -> bool:
        return self.slots.acquire(blocking=False)

    def abandon(self) -> None:
        self.slots.release()

    async def run_reserved(self, function: Callable[..., T], *args, timeout: float) -> T:
        try:
            future = self.executor.submit(function, *args)
        except Exception:
            self.slots.release()
            raise
        # A timed-out running thread keeps its slot until it actually exits.
        future.add_done_callback(lambda _: self.slots.release())
        return await asyncio.wait_for(asyncio.wrap_future(future), timeout=timeout)


class RequestBudget:
    def __init__(self, analysis_limit: int, upload_limit: int, global_limit: int,
                 clock: Callable[[], float] = monotonic):
        self.limits = {"analysis": analysis_limit, "upload": upload_limit}
        self.global_limit = global_limit
        self.clock = clock
        self.recent: deque[tuple[float, str, str]] = deque()
        self.by_client: Counter[tuple[str, str]] = Counter()
        self.lock = Lock()

    def admit(self, kind: str, peer: str) -> None:
        with self.lock:
            now = self.clock()
            while self.recent and self.recent[0][0] <= now - 60:
                _, expired_kind, expired_peer = self.recent.popleft()
                key = (expired_kind, expired_peer)
                self.by_client[key] -= 1
                if not self.by_client[key]:
                    del self.by_client[key]
            if len(self.recent) >= self.global_limit or self.by_client[(kind, peer)] >= self.limits[kind]:
                raise HTTPException(
                    429, detail={"code": "request_limit", "message": "Too many requests. Try again in a minute."},
                    headers={"Retry-After": "60", "Cache-Control": "no-store"},
                )
            self.recent.append((now, kind, peer))
            self.by_client[(kind, peer)] += 1

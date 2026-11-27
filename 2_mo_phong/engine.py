"""Lõi mô phỏng sự kiện rời rạc chạy trên asyncio. Thời gian ảo tính bằng giây."""
from __future__ import annotations

import asyncio
import heapq
import random


class CausalityError(RuntimeError):
    """Có sự kiện mang thời điểm nhỏ hơn đồng hồ ảo hiện tại."""


class Simulator:
    """Mỗi request là một coroutine. Đồng hồ ảo chỉ tiến khi mọi coroutine đều đang chờ."""

    def __init__(self, seed: int):
        self.now = 0.0
        self.events = 0
        self.rng_arrival = random.Random(f"{seed}-arrival")
        self.rng_service = random.Random(f"{seed}-service")
        self._heap: list = []
        self._seq = 0
        self._active = 0
        self._idle = asyncio.Event()
        self._tg: asyncio.TaskGroup | None = None
        self._tasks: set[asyncio.Task] = set()
        self._stop = False

    def future(self) -> asyncio.Future:
        return asyncio.get_running_loop().create_future()

    def spawn(self, coro) -> None:
        self._active += 1
        task = self._tg.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._task_done)

    def _task_done(self, task: asyncio.Task) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and task.exception() is None:
            self._block()

    def _block(self) -> None:
        self._active -= 1
        if self._active == 0:
            self._idle.set()

    def wake(self, fut: asyncio.Future) -> None:
        if not fut.done():
            self._active += 1
            fut.set_result(None)

    async def wait(self, fut: asyncio.Future) -> None:
        if not fut.done():
            self._block()
            await fut

    async def hold(self, delay: float) -> None:
        if delay < 0:
            raise CausalityError(f"delay âm: {delay}")
        fut = self.future()
        heapq.heappush(self._heap, (self.now + delay, self._seq, fut))
        self._seq += 1
        await self.wait(fut)

    def stop(self) -> None:
        self._stop = True

    async def run(self, *starters) -> None:
        async with asyncio.TaskGroup() as tg:
            self._tg = tg
            for coro in starters:
                self.spawn(coro)
            heap = self._heap
            while not self._stop:
                await self._idle.wait()
                self._idle.clear()
                if self._stop or not heap:
                    break
                t, _, fut = heapq.heappop(heap)
                if t < self.now:
                    raise CausalityError(f"t={t} < now={self.now}")
                self.now = t
                self.events += 1
                self.wake(fut)
            for task in list(self._tasks):
                task.cancel()

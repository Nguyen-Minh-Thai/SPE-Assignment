"""Mô hình máy chủ: c kênh CPU dùng chung một hàng đợi FCFS; chờ I/O không giữ CPU."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from engine import Simulator


@dataclass(frozen=True)
class Runtime:
    name: str
    cpu: int
    S_cpu: float


@dataclass
class Stats:
    warmup_count: int
    target: int
    issued: int = 0
    done: int = 0
    R: list = field(default_factory=list)
    W_cpu: list = field(default_factory=list)
    t_warm: float | None = None
    t_issue_end: float | None = None
    t_end: float = 0.0
    done_times: list = field(default_factory=list)
    busy_area: float = 0.0


class Server:
    """Node.js, Bun: cpu = 1 mỗi tiến trình (event loop). Loom: cpu = số carrier thread."""

    def __init__(self, sim: Simulator, rt: Runtime, D_io: float, stats: Stats):
        self.sim, self.rt, self.D_io, self.stats = sim, rt, D_io, stats
        self.busy = 0
        self.max_busy = 0
        self.queue: deque = deque()
        self.start_order: list[int] = []
        self._last = 0.0

    def _account(self) -> None:
        now, t_warm = self.sim.now, self.stats.t_warm
        if t_warm is not None and now > t_warm:
            self.stats.busy_area += self.busy * (now - max(self._last, t_warm))
        self._last = now

    async def handle(self, rid: int) -> None:
        sim = self.sim
        t0 = sim.now
        if self.busy < self.rt.cpu:
            self._account()
            self.busy += 1
            self.max_busy = max(self.max_busy, self.busy)
        else:
            fut = sim.future()
            self.queue.append(fut)
            await sim.wait(fut)
        self.start_order.append(rid)
        t_cpu = sim.now
        await sim.hold(sim.rng_service.expovariate(1 / self.rt.S_cpu))
        self._account()
        if self.queue:
            sim.wake(self.queue.popleft())
        else:
            self.busy -= 1
        await sim.hold(sim.rng_service.expovariate(1 / self.D_io))
        self._finish(rid, t0, t_cpu)

    def _finish(self, rid: int, t0: float, t_cpu: float) -> None:
        st = self.stats
        st.done += 1
        st.done_times.append(self.sim.now)
        if rid > st.warmup_count:
            st.R.append(self.sim.now - t0)
            st.W_cpu.append(t_cpu - t0)
        if st.done == st.warmup_count:
            st.t_warm = self.sim.now
            self._last = self.sim.now
        if st.done == st.target:
            st.t_end = self.sim.now
            self._account()
            self.sim.stop()


async def open_load(sim: Simulator, server: Server, lam: float) -> None:
    """Tải mở: request đến theo Poisson λ, không chờ phản hồi."""
    st = server.stats
    while st.issued < st.target:
        await sim.hold(sim.rng_arrival.expovariate(lam))
        st.issued += 1
        if st.issued == st.target:
            st.t_issue_end = sim.now
        sim.spawn(server.handle(st.issued))


async def closed_client(sim: Simulator, server: Server) -> None:
    """Tải đóng: một kết nối gửi request, chờ phản hồi rồi gửi tiếp."""
    st = server.stats
    while st.issued < st.target:
        st.issued += 1
        if st.issued == st.target:
            st.t_issue_end = sim.now
        await server.handle(st.issued)


def throughput(st: Stats) -> float:
    """Request hoàn thành mỗi giây trong cửa sổ đo: từ hết khởi động tới lúc request cuối được gửi.

    Không tính phần đuôi sau request cuối (khi tải đã ngừng) để X không bị kéo thấp.
    """
    start = st.t_warm if st.t_warm is not None else 0.0
    stop = st.t_issue_end if st.t_issue_end is not None and st.t_issue_end > start else st.t_end
    n = sum(1 for t in st.done_times if start < t <= stop)
    return n / (stop - start) if stop > start else 0.0

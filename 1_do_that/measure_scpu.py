"""Đo S_cpu: số giây CPU máy chủ dùng cho mỗi request (chạy được trên Ubuntu và Windows).

Gửi N request tuần tự (tải rất nhẹ, không xếp hàng), đọc tổng thời gian CPU (user + system)
của tiến trình máy chủ và mọi tiến trình con trước và sau:  S_cpu = ΔCPU / N.

python measure_scpu.py --pid <PID> --url http://localhost:8001/work --n 1000
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request

import psutil


def cpu_seconds(pid: int) -> float:
    proc = psutil.Process(pid)
    total = 0.0
    for p in [proc, *proc.children(recursive=True)]:
        try:
            t = p.cpu_times()
            total += t.user + t.system
        except psutil.NoSuchProcess:
            pass
    return total


def measure(pid: int, url: str, n: int = 1000, warmup: int = 300, timeout: float = 10.0) -> dict:
    get = lambda: urllib.request.urlopen(url, timeout=timeout).read()
    for _ in range(warmup):
        get()
    c0, t0 = cpu_seconds(pid), time.perf_counter()
    lat = []
    for _ in range(n):
        s = time.perf_counter()
        get()
        lat.append(time.perf_counter() - s)
    c1, t1 = cpu_seconds(pid), time.perf_counter()
    lat.sort()
    return dict(s_cpu_ms=(c1 - c0) / n * 1000, cpu_s=c1 - c0, n=n, wall_s=t1 - t0,
                median_light_ms=lat[len(lat) // 2] * 1000)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pid", type=int, required=True)
    ap.add_argument("--url", required=True)
    ap.add_argument("--n", type=int, default=1000)
    ap.add_argument("--warmup", type=int, default=300)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if not psutil.pid_exists(a.pid):
        ap.error(f"không có tiến trình PID {a.pid}")
    r = measure(a.pid, a.url, a.n, a.warmup)
    if a.json:
        print(json.dumps(r))
    else:
        print(f"S_cpu = {r['s_cpu_ms']:.3f} ms/request  (CPU {r['cpu_s']:.2f} s cho {r['n']} request, "
              f"{r['wall_s']:.1f} s)  trung vị ở tải nhẹ = {r['median_light_ms']:.2f} ms")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()

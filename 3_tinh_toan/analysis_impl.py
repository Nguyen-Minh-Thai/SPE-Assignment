from __future__ import annotations

import math
import statistics


def theory_response_time(rt, lam: float, D_io: float):
    c, S = rt.cpu, rt.S_cpu
    rho = lam * S / c
    if rho >= 1:
        return None
    a = lam * S
    tail = a ** c / (math.factorial(c) * (1 - rho))
    p0 = 1 / (sum(a ** k / math.factorial(k) for k in range(c)) + tail)
    Wq = tail * p0 / (c / S - lam)
    return Wq + S + D_io


def throughput_bound(rt, N: int | None, D_io: float):
    bound = rt.cpu / rt.S_cpu
    if N:
        bound = min(bound, N / (rt.S_cpu + D_io))
    return bound


def ci95(xs):
    m = statistics.fmean(xs)
    if len(xs) < 2:
        return m, 0.0
    return m, 1.96 * statistics.stdev(xs) / math.sqrt(len(xs))


def percentile(xs, q):
    s = sorted(xs)
    return s[int(q * (len(s) - 1))]

"""TẤT CẢ CÔNG THỨC TOÁN Ở MỘT CHỖ – muốn sửa công thức thì chỉ sửa file này.

Mô phỏng (2_mo_phong/run_compare.py) tự gọi các hàm dưới và in thêm cột lý thuyết
R_lt (thời gian phản hồi) và X_max (thông lượng tối đa).

Ký hiệu:  c = số kênh CPU (Node.js/Bun = 1, Loom = số carrier thread)
          S = S_cpu, thời gian CPU mỗi request (giây)     mu = 1/S
          lam = tốc độ request đến (request/giây)          D_io = thời gian chờ I/O (giây)
          N = số kết nối của tải đóng
"""
from __future__ import annotations

import math
import statistics

BAT_LY_THUYET = True     # False -> không in cột lý thuyết
Z_95 = 1.96              # hệ số cho khoảng tin cậy 95%


def erlang_c(c: int, a: float) -> float:
    """Xác suất một request phải chờ CPU trong hàng M/M/c (a = lam*S = tải đề nghị)."""
    rho = a / c
    tail = a ** c / (math.factorial(c) * (1 - rho))
    return tail / (sum(a ** k / math.factorial(k) for k in range(c)) + tail)


def theory_response_time(rt, lam: float, D_io: float):
    """R = Wq + S + D_io   (CPU là M/M/c, chờ I/O là trạm trễ không xếp hàng). None nếu rho >= 1."""
    c, S = rt.cpu, rt.S_cpu
    rho = lam * S / c
    if rho >= 1:
        return None
    Wq = erlang_c(c, lam * S) / (c / S - lam)
    return Wq + S + D_io


def throughput_bound(rt, N: int | None, D_io: float):
    """X_max = c / S  (nút cổ chai CPU);  tải đóng thêm định luật Little: X <= N / (S + D_io)."""
    bound = rt.cpu / rt.S_cpu
    if N:
        bound = min(bound, N / (rt.S_cpu + D_io))
    return bound


def ci95(xs):
    """Trung bình và nửa độ rộng khoảng tin cậy 95%: m ± Z_95 * s / sqrt(n)."""
    m = statistics.fmean(xs)
    if len(xs) < 2:
        return m, 0.0
    return m, Z_95 * statistics.stdev(xs) / math.sqrt(len(xs))


def percentile(xs, q):
    """Giá trị đứng ở vị trí q khi xếp tăng dần: q = 0.5 là trung vị, q = 0.99 là mức 99%."""
    s = sorted(xs)
    return s[int(q * (len(s) - 1))]

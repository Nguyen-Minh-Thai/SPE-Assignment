"""Cầu nối tới 3_tinh_toan/cong_thuc.py. Không sửa công thức ở đây."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "3_tinh_toan"))

import cong_thuc  # noqa: E402
from cong_thuc import ci95, percentile  # noqa: E402

__all__ = ["ci95", "percentile", "theory_response_time", "throughput_bound"]


def theory_response_time(rt, lam, D_io):
    return cong_thuc.theory_response_time(rt, lam, D_io) if cong_thuc.BAT_LY_THUYET else None


def throughput_bound(rt, N, D_io):
    return cong_thuc.throughput_bound(rt, N, D_io) if cong_thuc.BAT_LY_THUYET else None

"""Mô phỏng so sánh Node.js, Bun và Java Spring Loom (virtual thread).

python run_compare.py                         # 10 000 request mỗi lần, ρ = 0.5 và 0.85, 3 lần lặp
python run_compare.py --rho 0.3 0.5 0.7 0.85 0.95 --reps 10
python run_compare.py --closed 100            # tải đóng 100 kết nối
python run_compare.py --debug --csv ket_qua.csv   # in mọi biến, ghi bảng CSV
Đổi tên cột / công thức / câu chữ: sửa 0_dieu_khien/dau_ra.toml
"""
from __future__ import annotations

import argparse
import asyncio
import statistics
import sys
import time
from pathlib import Path

from analysis import ci95, percentile, theory_response_time, throughput_bound
from engine import Simulator
from model import Runtime, Server, Stats, closed_client, open_load, throughput

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "0_dieu_khien"))
from dau_ra import CONFIG, BangKetQua, CauHinhLoi, doc_runtime, doc_tham_so  # noqa: E402

MAX_REQUESTS = 10_000

def runtimes(cau_hinh: Path = CONFIG, chon=None) -> list[Runtime]:
    """Tên, cpu, S_cpu lấy từ [runtime.*] trong dau_ra.toml (sửa ở đó, không sửa ở đây)."""
    return [Runtime(r["ten"], cpu=r["cpu"], S_cpu=r["S_cpu"]) for r in doc_runtime(cau_hinh, chon).values()]


RUNTIMES = runtimes()


async def operation(rt: Runtime, seed: int, requests: int, D_io: float, lam=None, closed=0) -> dict:
    sim = Simulator(seed)
    stats = Stats(warmup_count=requests // 10, target=requests)
    server = Server(sim, rt, D_io, stats)
    starters = [closed_client(sim, server) for _ in range(closed)] if closed else [open_load(sim, server, lam)]
    await sim.run(*starters)
    t_warm = stats.t_warm if stats.t_warm is not None else 0.0
    T = max(stats.t_end - t_warm, 1e-12)
    return dict(
        X=throughput(stats),
        R=statistics.fmean(stats.R),
        median=percentile(stats.R, 0.50),
        r99=percentile(stats.R, 0.99),
        W_cpu=statistics.fmean(stats.W_cpu),
        U_cpu=stats.busy_area / T / rt.cpu,
        done=stats.done,
        events=sim.events,
        max_busy=server.max_busy,
        fcfs=server.start_order,
    )


def row_vars(rt: Runtime, res: list[dict], args, rho, lam, wall: float) -> dict:
    """Mọi biến mà dau_ra.toml dùng được ở mục [mo_phong]."""
    X, hX = ci95([r["X"] for r in res])
    R, hR = ci95([r["R"] for r in res])
    mean = lambda k: statistics.fmean(r[k] for r in res)
    return dict(runtime=rt.name, cpu=rt.cpu, S_cpu=rt.S_cpu, D_io=args.dio, D_io_ms=args.dio * 1000,
                rho=rho, lam=lam, N=args.closed or None, requests=args.requests, reps=args.reps,
                tai=f"N={args.closed}" if args.closed else f"ρ={rho:.2f} λ={lam:.0f}/s",
                X=X, hX=hX, R=R, hR=hR, trung_vi=mean("median"), r99=mean("r99"), W_cpu=mean("W_cpu"),
                U_cpu=mean("U_cpu"), tong_request=sum(r["done"] for r in res), thoi_gian_thuc=wall,
                R_lt=theory_response_time(rt, lam, args.dio) if lam else None,
                X_max=throughput_bound(rt, args.closed or None, args.dio))


async def main(args) -> list[str]:
    lines = []
    bang = BangKetQua("mo_phong", args.cau_hinh, debug=args.debug)
    print(bang.tieu_de_text(dict(requests=args.requests, reps=args.reps, D_io_ms=f"{args.dio * 1000:g}",
                                 D_io=args.dio, closed=args.closed)) + "\n")
    levels = [None] if args.closed else args.rho
    for rt in runtimes(args.cau_hinh, args.runtime):
        for rho in levels:
            lam = None if args.closed else rho * rt.cpu / rt.S_cpu
            t_wall = time.perf_counter()
            res = await asyncio.gather(*(operation(rt, s, args.requests, args.dio, lam, args.closed)
                                         for s in range(1, args.reps + 1)))
            wall = time.perf_counter() - t_wall
            line = bang.them(row_vars(rt, res, args, rho, lam, wall))
            print(line, flush=True)
            lines.append(line)
    if args.csv:
        path = bang.ghi_csv(args.csv)
        if path:
            print(f"\nĐã ghi bảng: {path}")
    for p in bang.ve_anh(args.anh) if getattr(args, "anh", None) else []:
        print(f"Đã lưu ảnh: {p}")
    return lines


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runtime", nargs="+", choices=["node", "bun", "loom"], help="chọn mô hình (mặc định: bat = true)")
    ap.add_argument("--requests", type=int, help=f"tối đa {MAX_REQUESTS} (mặc định: [tham_so])")
    ap.add_argument("--rho", type=float, nargs="+")
    ap.add_argument("--reps", type=int)
    ap.add_argument("--dio", type=float, help="thời gian chờ I/O trung bình (giây)")
    ap.add_argument("--closed", type=int, help=f"số kết nối tải đóng (0 = tải mở), tối đa {MAX_REQUESTS}")
    ap.add_argument("--cau-hinh", type=Path, default=CONFIG, help="file điều khiển (dau_ra.toml)")
    ap.add_argument("--csv", type=Path, default=None, help="ghi bảng kết quả ra file .csv")
    ap.add_argument("--debug", action="store_true", help="in mọi biến của từng dòng ra stderr")
    ap.add_argument("--anh", type=Path, help="thư mục lưu ảnh biểu đồ (mặc định: không vẽ)")
    args = ap.parse_args(argv)
    try:
        t = doc_tham_so(args.cau_hinh)
    except CauHinhLoi as e:
        ap.error(str(e))
    for k, ten in dict(requests="requests", rho="rho", reps="reps", dio="D_io", closed="closed").items():
        if getattr(args, k) is None:
            setattr(args, k, t[ten])
    if not 10 <= args.requests <= MAX_REQUESTS:
        ap.error(f"--requests phải trong khoảng 10..{MAX_REQUESTS}")
    if any(not 0 < r < 1 for r in args.rho):
        ap.error("--rho phải trong khoảng (0, 1)")
    if args.reps < 1 or not 0 <= args.closed <= MAX_REQUESTS or args.dio <= 0:
        ap.error(f"--reps >= 1, --closed trong 0..{MAX_REQUESTS}, --dio > 0")
    return args


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        with asyncio.Runner() as runner:
            runner.run(main(parse_args()))
    except CauHinhLoi as e:
        print(f"LỖI CẤU HÌNH: {e}", file=sys.stderr)
        sys.exit(1)

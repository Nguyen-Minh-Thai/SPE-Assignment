"""Chỉ tính toán lý thuyết (không mô phỏng, không đo thật).

python tinh_toan.py                       # các mô hình đang bật, mức tải trong dau_ra.toml
python tinh_toan.py --runtime node loom --rho 0.3 0.5 0.9
python tinh_toan.py --closed 100          # giới hạn thông lượng cho tải đóng N kết nối
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "0_dieu_khien"))

import cong_thuc  # noqa: E402
from dau_ra import CONFIG, BangKetQua, CauHinhLoi, doc_runtime, doc_tham_so  # noqa: E402


class RT:
    def __init__(self, cpu: int, S_cpu: float):
        self.cpu, self.S_cpu = cpu, S_cpu


def bien_dong(ten: str, cpu: int, S_cpu: float, D_io: float, rho=None, N=None) -> dict:
    rt = RT(cpu, S_cpu)
    lam = rho * cpu / S_cpu if rho is not None else None
    stable = lam is not None and lam * S_cpu / cpu < 1
    return dict(runtime=ten, cpu=cpu, S_cpu=S_cpu, D_io=D_io, D_io_ms=D_io * 1000, rho=rho, lam=lam, N=N,
                tai=f"N={N}" if N else f"ρ={rho:.2f} λ={lam:.0f}/s",
                U_lt=rho, P_cho=cong_thuc.erlang_c(cpu, lam * S_cpu) if stable else None,
                R_lt=cong_thuc.theory_response_time(rt, lam, D_io) if lam is not None else None,
                X_max=cong_thuc.throughput_bound(rt, N, D_io))


def chay(runtimes: dict, tham_so: dict, cau_hinh: Path = CONFIG, debug=False, csv_path=None, anh=None) -> list[str]:
    bang = BangKetQua("tinh_toan", cau_hinh, debug=debug)
    D = tham_so["D_io"]
    print(bang.tieu_de_text(dict(D_io=D, D_io_ms=f"{D * 1000:g}")) + "\n")
    lines = []
    for r in runtimes.values():
        levels = [(None, tham_so["closed"])] if tham_so["closed"] else [(rho, None) for rho in tham_so["rho"]]
        for rho, N in levels:
            line = bang.them(bien_dong(r["ten"], r["cpu"], r["S_cpu"], D, rho, N))
            print(line)
            lines.append(line)
    if csv_path and bang.ghi_csv(csv_path):
        print(f"\nĐã ghi bảng: {csv_path}")
    for p in bang.ve_anh(anh) if anh else []:
        print(f"Đã lưu ảnh: {p}")
    return lines


def main(argv=None) -> int:
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runtime", nargs="+", choices=["node", "bun", "loom"])
    ap.add_argument("--rho", type=float, nargs="+")
    ap.add_argument("--closed", type=int)
    ap.add_argument("--dio", type=float)
    ap.add_argument("--cau-hinh", type=Path, default=CONFIG)
    ap.add_argument("--csv", type=Path)
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--anh", type=Path, help="thư mục lưu ảnh biểu đồ (mặc định: không vẽ)")
    a = ap.parse_args(argv)
    try:
        t = doc_tham_so(a.cau_hinh)
        t.update({k: v for k, v in dict(rho=a.rho, closed=a.closed, D_io=a.dio).items() if v is not None})
        if any(not 0 < r < 1 for r in t["rho"]):
            ap.error("--rho phải trong (0, 1)")
        chay(doc_runtime(a.cau_hinh, a.runtime), t, a.cau_hinh, a.debug, a.csv, a.anh)
    except CauHinhLoi as e:
        print(f"LỖI CẤU HÌNH: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

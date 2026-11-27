"""Bảng điều khiển chung: chọn PHẦN và MÔ HÌNH trước khi chạy.

  python chay.py                                  # menu hỏi từng bước
  python chay.py tinh-toan                        # chỉ tính toán lý thuyết
  python chay.py mo-phong --runtime node loom     # chỉ mô phỏng Node.js và Loom
  python chay.py do-that  --runtime bun           # chỉ đo thật Bun
  python chay.py all                              # tính toán -> mô phỏng -> đo thật
  python chay.py kiem-tra                         # kiểm tra dau_ra.toml (không chạy gì)
Thêm --debug để in mọi biến, --dry-run để xem lệnh sẽ chạy mà không chạy.
Mọi tên / công thức / câu chữ / cột đầu ra: sửa trong 0_dieu_khien/dau_ra.toml.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "0_dieu_khien"))
from dau_ra import CONFIG, KHOA_RUNTIME, BangKetQua, CauHinhLoi, doc_runtime, so_sanh  # noqa: E402

PHAN = ("tinh-toan", "mo-phong", "do-that")
THU_MUC_KQ = ROOT / "ket_qua"
THU_MUC_ANH = THU_MUC_KQ / "anh"   # mọi ảnh của mọi phần gom về đây; trùng tên -> _2, _3


def lenh(phan: str, runtimes: list[str], cau_hinh: Path, debug: bool, nhan: str) -> list[list[str]]:
    """Danh sách lệnh con cho một phần. Đo thật: mỗi mô hình một lệnh."""
    py = [sys.executable]
    chung = ["--cau-hinh", str(cau_hinh)] + (["--debug"] if debug else [])
    anh = ["--anh", str(THU_MUC_ANH)]
    if phan == "tinh-toan":
        return [py + [str(ROOT / "3_tinh_toan" / "tinh_toan.py"), "--runtime", *runtimes,
                      "--csv", str(THU_MUC_KQ / f"tinh_toan_{nhan}.csv"), *anh, *chung]]
    if phan == "mo-phong":
        return [py + [str(ROOT / "2_mo_phong" / "run_compare.py"), "--runtime", *runtimes,
                      "--csv", str(THU_MUC_KQ / f"mo_phong_{nhan}.csv"), *anh, *chung]]
    # đo thật: mỗi mô hình 1 lệnh, KHÔNG vẽ ảnh riêng -> chay.py vẽ 1 ảnh gộp sau khi đo xong cả lượt
    return [py + [str(ROOT / "1_do_that" / "run_bench.py"), r, "--out", str(THU_MUC_KQ), *chung] for r in runtimes]


def ve_anh_do_that(thu_muc: Path, bat_dau: float, cau_hinh: Path) -> list[Path]:
    """Gộp mọi lần đo thật của lượt chạy này vào 1 bảng -> ảnh [[do_that.anh]] có đủ các mô hình."""
    import json
    bang = BangKetQua("do_that", cau_hinh)
    for f in sorted(thu_muc.glob("*.bien.json"), key=lambda p: p.stat().st_mtime):
        d = json.loads(f.read_text(encoding="utf-8"))
        if d["phan"] == "do_that" and f.stat().st_mtime >= bat_dau:
            for b in d["hang"]:
                bang.them(b)
    return bang.ve_anh(THU_MUC_ANH)


def chon_file_so_sanh(thu_muc: Path, bat_dau: float) -> list[Path]:
    """Phần vừa chạy: lấy file của lần này. Phần không chạy lần này: lấy file mới nhất đã có
    (đo thật: mới nhất cho từng mô hình) -> ảnh so sánh luôn đủ lý thuyết / mô phỏng / đo thật."""
    import json
    tat_ca = sorted(thu_muc.glob("*.bien.json"), key=lambda p: p.stat().st_mtime)
    moi = [p for p in tat_ca if p.stat().st_mtime >= bat_dau]
    phan_moi = {json.loads(p.read_text(encoding="utf-8"))["phan"] for p in moi}
    cu: dict = {}
    for p in tat_ca:
        if p in moi:
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        if d["phan"] in phan_moi:
            continue
        khoa = (d["phan"], d["hang"][0].get("runtime") if d["phan"] == "do_that" and d["hang"] else None)
        cu[khoa] = p          # tăng dần theo thời gian -> giữ file mới nhất
    return list(cu.values()) + moi


def chon_runtime(chon, cau_hinh: Path) -> list[str]:
    return list(doc_runtime(cau_hinh, chon))


def menu(hoi=input) -> tuple[list[str], list[str] | None]:
    print("Chọn phần chạy:  1) tính toán  2) mô phỏng  3) đo thật  4) tất cả  5) kiểm tra cấu hình")
    c = hoi("Số [4]: ").strip() or "4"
    phan = {"1": ["tinh-toan"], "2": ["mo-phong"], "3": ["do-that"], "4": list(PHAN), "5": ["kiem-tra"]}.get(c)
    if phan is None:
        raise ValueError(f"lựa chọn không hợp lệ: {c}")
    if phan == ["kiem-tra"]:
        return phan, None
    print("Chọn mô hình (cách nhau bởi dấu cách): node bun loom  — Enter = các mô hình đang bật trong dau_ra.toml")
    r = hoi("Mô hình: ").split()
    sai = [x for x in r if x not in KHOA_RUNTIME]
    if sai:
        raise ValueError(f"mô hình không hợp lệ: {sai}")
    return phan, r or None


def chay(phan_list, chon, cau_hinh=CONFIG, debug=False, dry_run=False, run=subprocess.call) -> int:
    if phan_list == ["kiem-tra"]:
        return run([sys.executable, str(ROOT / "0_dieu_khien" / "dau_ra.py"), "--kiem-tra", "--file", str(cau_hinh)])
    runtimes = chon_runtime(chon, cau_hinh)
    if not runtimes:
        print("Không có mô hình nào được chọn / bật (xem [runtime.*] bat = true).", file=sys.stderr)
        return 1
    THU_MUC_KQ.mkdir(exist_ok=True)
    bat_dau = time.time() - 1
    nhan, loi = time.strftime("%Y%m%d_%H%M%S"), 0
    for phan in [p for p in PHAN if p in phan_list]:
        print(f"\n===== {phan.upper()} : {', '.join(runtimes)} =====", flush=True)
        for cmd in lenh(phan, runtimes, cau_hinh, debug, nhan):
            if dry_run:
                print(" ".join(cmd))
                continue
            rc = run(cmd)
            if rc:
                print(f"[!] lệnh lỗi (mã {rc}): {' '.join(cmd)}", file=sys.stderr)
                loi += 1
    if not dry_run and "do-that" in phan_list:
        for p in ve_anh_do_that(THU_MUC_KQ, bat_dau, cau_hinh):
            print(f"Ảnh đo thật (gộp): {p}")
    if not dry_run:
        for p in so_sanh(chon_file_so_sanh(THU_MUC_KQ, bat_dau), THU_MUC_KQ, cau_hinh, thu_muc_anh=THU_MUC_ANH):
            print(f"So sánh 3 mô hình: {p}")
    if not dry_run and THU_MUC_ANH.exists():
        anh = sorted(THU_MUC_ANH.glob("*.png"))
        print(f"\nẢnh đã thu ({len(anh)}) trong {THU_MUC_ANH}:")
        for p in anh:
            print("  " + p.name)
    return 1 if loi else 0


def main(argv=None, hoi=input) -> int:
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("phan", nargs="?", choices=["all", *PHAN, "kiem-tra"])
    ap.add_argument("--runtime", nargs="+", choices=list(KHOA_RUNTIME))
    ap.add_argument("--cau-hinh", type=Path, default=CONFIG)
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.phan is None:
            phan, chon = menu(hoi)
        else:
            phan, chon = (list(PHAN) if a.phan == "all" else [a.phan]), a.runtime
        return chay(phan, chon, a.cau_hinh, a.debug, a.dry_run)
    except (CauHinhLoi, ValueError) as e:
        print(f"LỖI: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

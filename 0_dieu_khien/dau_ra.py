"""Bộ điều khiển đầu ra: đọc dau_ra.toml, tính công thức, in và ghi CSV.

python 0_dieu_khien/dau_ra.py --kiem-tra     # kiểm tra file cấu hình bằng dữ liệu mẫu
python 0_dieu_khien/dau_ra.py --bien         # liệt kê biến dùng được cho từng phần
"""
from __future__ import annotations

import argparse
import ast
import csv
import json
import math
import sys
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CONFIG = HERE / "dau_ra.toml"
sys.path.insert(0, str(ROOT / "3_tinh_toan"))

import cong_thuc  # noqa: E402


class CauHinhLoi(ValueError):
    """Lỗi trong dau_ra.toml, kèm chỉ dẫn sửa."""


def _R_ly_thuyet(cpu, S_cpu, lam, D_io):
    return cong_thuc.theory_response_time(_RT(cpu, S_cpu), lam, D_io)


def _X_toi_da(cpu, S_cpu, N, D_io):
    return cong_thuc.throughput_bound(_RT(cpu, S_cpu), N, D_io)


class _RT:
    def __init__(self, cpu, S_cpu):
        self.cpu, self.S_cpu = cpu, S_cpu


HAM = dict(abs=abs, min=min, max=max, round=round, sqrt=math.sqrt, log=math.log, exp=math.exp, pow=pow,
           erlang_c=cong_thuc.erlang_c, R_ly_thuyet=_R_ly_thuyet, X_toi_da=_X_toi_da)

_NUT_CHO_PHEP = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare, ast.IfExp, ast.Call,
                 ast.Name, ast.Load, ast.Constant, ast.operator, ast.unaryop, ast.boolop, ast.cmpop)


def bien_dich(bieu_thuc: str, noi: str):
    """Kiểm tra và biên dịch một công thức; chỉ cho phép phép toán, so sánh, if-else và hàm trong HAM."""
    try:
        cay = ast.parse(bieu_thuc, mode="eval")
    except SyntaxError as e:
        raise CauHinhLoi(f"{noi}: công thức sai cú pháp '{bieu_thuc}' ({e.msg})") from None
    for nut in ast.walk(cay):
        if not isinstance(nut, _NUT_CHO_PHEP):
            raise CauHinhLoi(f"{noi}: không được dùng '{type(nut).__name__}' trong '{bieu_thuc}'")
        if isinstance(nut, ast.Call) and not (isinstance(nut.func, ast.Name) and nut.func.id in HAM):
            raise CauHinhLoi(f"{noi}: chỉ gọi được các hàm {sorted(HAM)}")
    return compile(cay, noi, "eval")


def tinh(ma, bien: dict, noi: str, debug=False):
    try:
        return eval(ma, {"__builtins__": {}, **HAM}, bien)
    except NameError as e:
        raise CauHinhLoi(f"{noi}: {e}. Biến có sẵn: {', '.join(sorted(bien))}") from None
    except TypeError:
        if debug:
            print(f"[debug] {noi}: có giá trị None trong công thức -> in '-'", file=sys.stderr)
        return None
    except (ZeroDivisionError, ValueError, OverflowError) as e:
        if debug:
            print(f"[debug] {noi}: {e} -> in '-'", file=sys.stderr)
        return None


def doc_cau_hinh(path: Path = CONFIG) -> dict:
    try:
        with open(path, "rb") as f:
            return tomllib.load(f)
    except FileNotFoundError:
        raise CauHinhLoi(f"không thấy {path}") from None
    except tomllib.TOMLDecodeError as e:
        raise CauHinhLoi(f"{path.name} sai cú pháp TOML: {e}") from None


KHOA_RUNTIME = ("node", "bun", "loom")
MAX_REQUESTS = 10_000


def doc_runtime(path: Path = CONFIG, chon=None, ca_tat: bool = False) -> dict:
    """{khoá: {ten, cpu, S_cpu, rate, bat}} theo thứ tự node, bun, loom.

    chon: danh sách khoá muốn chạy (None = các mô hình bat = true). ca_tat: lấy cả mô hình đang tắt.
    """
    sec = doc_cau_hinh(path).get("runtime", {})
    out = {}
    for k in KHOA_RUNTIME:
        r = {"ten": k, "bat": True, "cpu": 1, "S_cpu": 0.001, "rate": 100, **sec.get(k, {})}
        if not isinstance(r["cpu"], int) or r["cpu"] < 1:
            raise CauHinhLoi(f"[runtime.{k}] cpu phải là số nguyên >= 1")
        if not r["S_cpu"] > 0 or not r["rate"] > 0:
            raise CauHinhLoi(f"[runtime.{k}] S_cpu và rate phải > 0 (S_cpu tính bằng giây)")
        out[k] = r
    la = set(sec) - set(KHOA_RUNTIME)
    if la:
        raise CauHinhLoi(f"[runtime] chỉ có node, bun, loom; không biết {sorted(la)}")
    if chon:
        sai = set(chon) - set(KHOA_RUNTIME)
        if sai:
            raise CauHinhLoi(f"mô hình không hợp lệ {sorted(sai)}; chọn trong node, bun, loom")
        return {k: out[k] for k in KHOA_RUNTIME if k in chon}
    return out if ca_tat else {k: v for k, v in out.items() if v["bat"]}


def doc_tham_so(path: Path = CONFIG) -> dict:
    t = {"requests": MAX_REQUESTS, "rho": [0.5, 0.85], "reps": 3, "D_io": 0.02, "closed": 0,
         "connections": 500, "cpu_iters": 2000, "payload": 1024, **doc_cau_hinh(path).get("tham_so", {})}
    if not 10 <= t["requests"] <= MAX_REQUESTS:
        raise CauHinhLoi(f"[tham_so] requests phải trong 10..{MAX_REQUESTS}")
    if not 0 <= t["closed"] <= MAX_REQUESTS or not 1 <= t["connections"] <= MAX_REQUESTS:
        raise CauHinhLoi(f"[tham_so] closed trong 0..{MAX_REQUESTS}, connections trong 1..{MAX_REQUESTS}")
    if any(not 0 < r < 1 for r in t["rho"]) or t["reps"] < 1 or t["D_io"] <= 0:
        raise CauHinhLoi("[tham_so] rho trong (0, 1), reps >= 1, D_io > 0")
    return t


def doc_may(path: Path = CONFIG) -> dict:
    m = {"server_cores": "tu_dong", "load_cores": "tu_dong", **doc_cau_hinh(path).get("may", {})}
    return {k: (None if v in ("tu_dong", "", None) else str(v)) for k, v in m.items()}


class BangKetQua:
    """Một phần đầu ra ('mo_phong' hoặc 'do_that')."""

    def __init__(self, phan: str, path: Path = CONFIG, debug: bool = False):
        cfg = doc_cau_hinh(path)
        if phan not in cfg:
            raise CauHinhLoi(f"{path.name} thiếu mục [{phan}]")
        self.phan, self.debug = phan, debug
        self.chung = {"gia_tri_trong": "-", "ngan_cach": "  ", "xuat_csv": True, **cfg.get("chung", {})}
        sec = cfg[phan]
        self.tieu_de = sec.get("tieu_de", "")
        self.cong_thuc = [(ten, bien_dich(bt, f"[{phan}.cong_thuc] {ten}"))
                          for ten, bt in sec.get("cong_thuc", {}).items()]
        self.cot = []
        for i, c in enumerate(sec.get("cot", []), 1):
            noi = f"[[{phan}.cot]] số {i} ('{c.get('ten', '')}')"
            if "bieu_thuc" not in c:
                raise CauHinhLoi(f"{noi}: thiếu bieu_thuc")
            if not c.get("bat", True):
                continue
            cot_csv = c.get("ten_csv") or c.get("ten", "").strip(" =:|") or c["bieu_thuc"]
            if c.get("don_vi") and not c.get("ten_csv"):
                cot_csv += f" ({c['don_vi']})"
            self.cot.append(dict(cot_csv=cot_csv, ten=c.get("ten", ""), don_vi=c.get("don_vi", ""), dinh_dang=c.get("dinh_dang", ""),
                                 ma=bien_dich(c["bieu_thuc"], noi),
                                 sai_so=bien_dich(c["sai_so"], noi + " sai_so") if c.get("sai_so") else None,
                                 noi=noi))
        self.hang: list[dict] = []
        self.bien_hang: list[dict] = []
        self.anh = []
        for i, a in enumerate(sec.get("anh", []), 1):
            noi = f"[[{phan}.anh]] số {i} ('{a.get('ten_file', '')}')"
            for k in ("ten_file", "y"):
                if not a.get(k):
                    raise CauHinhLoi(f"{noi}: thiếu {k}")
            if a.get("loai", "cot") not in ("cot", "duong"):
                raise CauHinhLoi(f"{noi}: loai chỉ là 'cot' hoặc 'duong'")
            if not a.get("bat", True):
                continue
            self.anh.append(dict(
                ten_file=a["ten_file"], tieu_de=a.get("tieu_de", ""), loai=a.get("loai", "cot"),
                truc_x=a.get("truc_x", ""), truc_y=a.get("truc_y", ""), noi=noi,
                x=bien_dich(a.get("x", "runtime"), noi + " x"), y=bien_dich(a["y"], noi + " y"),
                nhom=bien_dich(a["nhom"], noi + " nhom") if a.get("nhom") else None))

    def _dinh_dang(self, v, kieu: str, noi: str) -> str:
        if v is None:
            return self.chung["gia_tri_trong"]
        try:
            return format(v, kieu)
        except (ValueError, TypeError):
            raise CauHinhLoi(f"{noi}: dinh_dang '{kieu}' không dùng được cho giá trị {v!r}") from None

    def tieu_de_text(self, bien: dict) -> str:
        try:
            return self.tieu_de.format(**bien)
        except KeyError as e:
            raise CauHinhLoi(f"[{self.phan}] tieu_de dùng biến {e} không có. Biến có sẵn: {', '.join(sorted(bien))}")

    def them(self, bien: dict) -> str:
        bien = dict(bien)
        for ten, ma in self.cong_thuc:
            bien[ten] = tinh(ma, bien, f"[{self.phan}.cong_thuc] {ten}", self.debug)
        phan, gia_tri = [], {}
        for c in self.cot:
            v = tinh(c["ma"], bien, c["noi"], self.debug)
            s = self._dinh_dang(v, c["dinh_dang"], c["noi"])
            if c["sai_so"] is not None and v is not None:
                e = tinh(c["sai_so"], bien, c["noi"] + " sai_so", self.debug)
                if e is not None:
                    s += "±" + self._dinh_dang(e, c["dinh_dang"].lstrip("0123456789"), c["noi"])
            phan.append(" ".join(x for x in (c["ten"], s, c["don_vi"]) if x))
            gia_tri[c["cot_csv"]] = v
        if self.debug:
            print("[debug] " + ", ".join(f"{k}={v!r}" for k, v in sorted(bien.items())
                                         if isinstance(v, (int, float, str)) or v is None), file=sys.stderr)
        self.hang.append(gia_tri)
        self.bien_hang.append(bien)
        return self.chung["ngan_cach"].join(phan)

    def ghi_csv(self, path: Path) -> Path | None:
        if not self.chung["xuat_csv"] or not self.hang:
            return None
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=list(self.hang[0]))
            w.writeheader()
            w.writerows(self.hang)
        # biến thô (để chay.py gom so sánh 3 mô hình, không phụ thuộc tên cột bạn đặt)
        bien = [{k: v for k, v in b.items() if isinstance(v, (int, float, str)) or v is None} for b in self.bien_hang]
        path.with_suffix(".bien.json").write_text(json.dumps(dict(phan=self.phan, hang=bien), ensure_ascii=False),
                                                  encoding="utf-8")
        return path

    def du_lieu_anh(self, a: dict) -> dict:
        """{nhóm: [(x, y), ...]} cho một ảnh; bỏ điểm có y = None."""
        out: dict = {}
        for b in self.bien_hang:
            y = tinh(a["y"], b, a["noi"] + " y", self.debug)
            if y is None:
                continue
            g = tinh(a["nhom"], b, a["noi"] + " nhom", self.debug) if a["nhom"] else ""
            out.setdefault(str(g), []).append((tinh(a["x"], b, a["noi"] + " x", self.debug), y))
        return out

    def ve_anh(self, thu_muc: Path) -> list[Path]:
        """Vẽ mọi ảnh bật trong [[<phan>.anh]] vào thu_muc. Tên trùng -> _2, _3..."""
        if not self.anh or not self.bien_hang:
            return []
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
        except ImportError:
            print("[!] chưa cài matplotlib -> bỏ qua ảnh (pip install matplotlib)", file=sys.stderr)
            return []
        thu_muc.mkdir(parents=True, exist_ok=True)
        ra = []
        for a in self.anh:
            data = self.du_lieu_anh(a)
            if not data:
                continue
            fig, ax = plt.subplots(figsize=(8, 4.5), dpi=120)
            if a["loai"] == "duong":
                for g, pts in data.items():
                    pts = sorted(pts, key=lambda t: t[0])
                    ax.plot([p[0] for p in pts], [p[1] for p in pts], marker="o", linewidth=2, label=g or None)
            else:
                xs = list(dict.fromkeys(str(x) for pts in data.values() for x, _ in pts))
                w = 0.8 / len(data)
                for j, (g, pts) in enumerate(data.items()):
                    m = {str(x): y for x, y in pts}
                    ax.bar([i + j * w - 0.4 + w / 2 for i in range(len(xs))], [m.get(x, 0) for x in xs], w * 0.9,
                           label=g or None)
                ax.set_xticks(range(len(xs)), xs)
            ax.set_title(a["tieu_de"]); ax.set_xlabel(a["truc_x"]); ax.set_ylabel(a["truc_y"])
            ax.grid(axis="y", alpha=0.3)
            if any(data):
                ax.legend()
            fig.tight_layout()
            path = ten_khong_trung(thu_muc / a["ten_file"])
            fig.savefig(path)
            plt.close(fig)
            ra.append(path)
        return ra


def ten_khong_trung(path: Path) -> Path:
    """anh.png đã có -> anh_2.png, anh_3.png ..."""
    path = Path(path)
    if path.suffix == "":
        path = path.with_suffix(".png")
    if not path.exists():
        return path
    i = 2
    while (p := path.with_name(f"{path.stem}_{i}{path.suffix}")).exists():
        i += 1
    return p


GOP = {"max": max, "min": min, "tb": lambda xs: sum(xs) / len(xs)}


def doc_so_sanh(path: Path = CONFIG) -> dict:
    s = {"bat": True, "ten_file": "so_sanh_req_s.png", "ten_csv": "so_sanh_req_s.csv", "tieu_de": "",
         "truc_y": "req/s", "nguon": [], **doc_cau_hinh(path).get("so_sanh", {})}
    for i, n in enumerate(s["nguon"], 1):
        noi = f"[[so_sanh.nguon]] số {i}"
        if n.get("phan") not in MAU:
            raise CauHinhLoi(f"{noi}: phan phải là {', '.join(MAU)}")
        if n.get("gop", "max") not in GOP:
            raise CauHinhLoi(f"{noi}: gop chỉ là max, min, tb")
        n["ma"] = bien_dich(n.get("y", "X"), noi + " y")
        n.setdefault("nhan", n["phan"])
    return s


def so_sanh(file_bien: list[Path], thu_muc: Path, path: Path = CONFIG, ve=True, thu_muc_anh: Path | None = None) -> list[Path]:
    """Gom các file *.bien.json của 1 lần chạy -> CSV + ảnh so sánh req/s theo mô hình."""
    cfg = doc_so_sanh(path)
    if not cfg["bat"] or not cfg["nguon"]:
        return []
    theo_phan: dict = {}
    for f in file_bien:
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        theo_phan.setdefault(d["phan"], []).extend(d["hang"])
    bang: dict = {}
    for n in cfg["nguon"]:
        nhom: dict = {}
        for b in theo_phan.get(n["phan"], []):
            y = tinh(n["ma"], b, "[[so_sanh.nguon]] " + n["nhan"])
            if y is not None:
                nhom.setdefault(str(b.get("runtime", "?")), []).append(y)
        for rt, ys in nhom.items():
            bang.setdefault(rt, {})[n["nhan"]] = GOP[n.get("gop", "max")](ys)
    if not bang:
        return []
    thu_muc.mkdir(parents=True, exist_ok=True)
    nhan = [n["nhan"] for n in cfg["nguon"]]
    p_csv = ten_khong_trung(thu_muc / cfg["ten_csv"])
    with open(p_csv, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["runtime", *nhan])
        for rt, v in bang.items():
            w.writerow([rt, *(round(v[k], 2) if k in v else "" for k in nhan)])
    ra = [p_csv]
    if not ve:
        return ra
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("[!] chưa cài matplotlib -> chỉ có CSV so sánh", file=sys.stderr)
        return ra
    co = [k for k in nhan if any(k in v for v in bang.values())]
    rts = list(bang)
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=120)
    w = 0.8 / len(co)
    for j, k in enumerate(co):
        xs = [i + j * w - 0.4 + w / 2 for i in range(len(rts))]
        ys = [bang[r].get(k, 0) for r in rts]
        bars = ax.bar(xs, ys, w * 0.9, label=k)
        ax.bar_label(bars, fmt="%.0f", fontsize=8)
    ax.set_xticks(range(len(rts)), rts)
    ax.set_title(cfg["tieu_de"]); ax.set_ylabel(cfg["truc_y"]); ax.grid(axis="y", alpha=0.3)
    ax.margins(y=0.12)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.08), ncol=len(co), frameon=False)
    fig.tight_layout()
    (thu_muc_anh or thu_muc).mkdir(parents=True, exist_ok=True)
    p_png = ten_khong_trung((thu_muc_anh or thu_muc) / cfg["ten_file"])
    fig.savefig(p_png)
    plt.close(fig)
    return ra + [p_png]


MAU = {
    "mo_phong": dict(runtime="Node.js 22", cpu=1, S_cpu=0.001, D_io=0.02, D_io_ms=20, tai="ρ=0.85 λ=850/s",
                     rho=0.85, lam=850.0, N=None, requests=10000, reps=3, X=843.5, hX=1.8, R=0.0268, hR=0.0007,
                     trung_vi=0.0214, r99=0.1003, W_cpu=0.0057, U_cpu=0.846, tong_request=30000,
                     thoi_gian_thuc=1.2, R_lt=0.02667, X_max=1000.0),
    "tinh_toan": dict(runtime="Node.js 22", cpu=1, S_cpu=0.001, D_io=0.02, D_io_ms=20, tai="ρ=0.85 λ=850/s",
                      rho=0.85, lam=850.0, N=None, R_lt=0.02667, X_max=1000.0, P_cho=0.85, U_lt=0.85),
    "do_that": dict(runtime="node", rate=100, requests=10000, ok=10000, errors=0, X=99.8, mean=22.3,
                    median=22.2, p95=23.9, p99=25.1, max=40.2, duration_s=100.4, S_cpu_ms=1.1,
                    cpu_percent=12.5, rss_mb=60.2, ctx_per_s=400.0, connections=500),
}


def main(argv=None) -> int:
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kiem-tra", action="store_true")
    ap.add_argument("--bien", action="store_true")
    ap.add_argument("--file", type=Path, default=CONFIG)
    a = ap.parse_args(argv)
    if a.bien:
        for phan, bien in MAU.items():
            print(f"[{phan}] " + ", ".join(sorted(bien)))
        return 0
    try:
        doc_runtime(a.file)
        doc_tham_so(a.file)
        doc_may(a.file)
        doc_so_sanh(a.file)
        for phan, bien in MAU.items():
            bang = BangKetQua(phan, a.file, debug=True)
            print(bang.tieu_de_text(bien))
            print(bang.them(bien))
            for anh in bang.anh:
                bang.du_lieu_anh(anh)
                print(f"  ảnh: {anh['ten_file']} ({anh['loai']})")
            print()
    except CauHinhLoi as e:
        print(f"LỖI CẤU HÌNH: {e}", file=sys.stderr)
        return 1
    print("Cấu hình hợp lệ.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

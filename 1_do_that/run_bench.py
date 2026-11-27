"""Chạy trọn một lần đo thật cho một runtime (Ubuntu, VMware, WSL2 hoặc Windows).

python run_bench.py node  --rate 200  --requests 10000
python run_bench.py bun   --rate 500  --requests 10000
python run_bench.py loom  --rate 1500 --requests 10000
python run_bench.py node --dry-run        # chỉ in kế hoạch, không chạy
python run_bench.py node --debug          # ghi log máy chủ, in mọi biến kết quả
Đổi tên cột / công thức / câu chữ: sửa 0_dieu_khien/dau_ra.toml

Các bước: kiểm tra công cụ và cổng -> (build Spring nếu cần) -> bật máy chủ trên nửa số nhân
-> chờ sẵn sàng -> đo S_cpu -> bắn tải bằng loadgen.mjs trên nửa nhân còn lại, đồng thời
ghi CPU/RAM/chuyển ngữ cảnh mỗi giây -> tắt máy chủ -> lưu ket_qua/<runtime>_<rate>_<giờ>.json
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import psutil

import measure_scpu

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "0_dieu_khien"))
from dau_ra import CONFIG, BangKetQua, CauHinhLoi, doc_may, doc_runtime, doc_tham_so  # noqa: E402

HERE = Path(__file__).resolve().parent
MAX_REQUESTS = 10_000
SPRING_DIR = HERE / "spring-loom"
SPRING_JAR = SPRING_DIR / "target" / "spring-loom.jar"

RUNTIMES = {
    "node": dict(port=8001, tool="node", args=["app_node.js"]),
    "bun": dict(port=8002, tool="bun", args=["app_bun.ts"]),
    "loom": dict(port=8004, tool="java", args=["-jar", str(SPRING_JAR)]),
}


class BenchError(RuntimeError):
    pass


def which(tool: str) -> str:
    path = shutil.which(tool)
    if path is None:
        raise BenchError(f"Không tìm thấy '{tool}'. Cài đặt theo README rồi mở terminal mới.")
    return path


def launcher(path: str) -> list[str]:
    """Trên Windows, file .cmd/.bat (như mvn.cmd) phải chạy qua cmd /c."""
    if os.name == "nt" and path.lower().endswith((".cmd", ".bat")):
        return ["cmd", "/c", path]
    return [path]


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def raise_open_files(limit: int = MAX_REQUESTS + 1024) -> None:
    """Ubuntu/VMware mặc định chỉ cho 1024 kết nối mở; nâng lên đủ cho 10 000 (không cần sudo)."""
    try:
        import resource
    except ImportError:
        return
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    target = limit if hard == resource.RLIM_INFINITY else min(limit, hard)
    if soft < target:
        resource.setrlimit(resource.RLIMIT_NOFILE, (target, hard))


def parse_cores(text: str) -> list[int]:
    """'0-3' hoặc '0,2,4' -> danh sách nhân."""
    cores = []
    for part in text.split(","):
        lo, _, hi = part.partition("-")
        cores += range(int(lo), int(hi or lo) + 1)
    return cores


def split_cores(n: int | None = None) -> tuple[list[int], list[int]]:
    """Nửa đầu số nhân cho máy chủ, nửa sau cho máy phát tải. Máy 1 nhân thì dùng chung."""
    n = n or psutil.cpu_count(logical=True) or 1
    if n < 2:
        return [0], [0]
    half = n // 2
    return list(range(half)), list(range(half, n))


def set_affinity(pid: int, cores: list[int]) -> bool:
    try:
        psutil.Process(pid).cpu_affinity(cores)
        return True
    except (AttributeError, psutil.Error, OSError):
        return False


def build_spring() -> None:
    if SPRING_JAR.exists():
        return
    mvn = which("mvn")
    print("Build Spring Boot lần đầu (cần internet)...", flush=True)
    r = subprocess.run([*launcher(mvn), "-q", "-DskipTests", "package"], cwd=SPRING_DIR)
    if r.returncode != 0 or not SPRING_JAR.exists():
        raise BenchError("Build Spring thất bại; xem lỗi của mvn ở trên.")


def server_command(runtime: str) -> list[str]:
    spec = RUNTIMES[runtime]
    return [*launcher(which(spec["tool"])), *spec["args"]]


def wait_ready(url: str, proc: subprocess.Popen, timeout: float = 90.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise BenchError(f"Máy chủ thoát sớm với mã {proc.returncode}.")
        try:
            urllib.request.urlopen(url, timeout=2).read()
            return
        except (urllib.error.URLError, OSError):
            time.sleep(0.5)
    raise BenchError(f"Máy chủ không trả lời {url} sau {timeout:.0f} s.")


def stop_tree(proc: subprocess.Popen) -> None:
    try:
        parent = psutil.Process(proc.pid)
        procs = [*parent.children(recursive=True), parent]
    except psutil.NoSuchProcess:
        return
    for p in procs:
        try:
            p.terminate()
        except psutil.NoSuchProcess:
            pass
    _, alive = psutil.wait_procs(procs, timeout=5)
    for p in alive:
        try:
            p.kill()
        except psutil.NoSuchProcess:
            pass


class Monitor(threading.Thread):
    """Mỗi giây ghi %CPU, RSS và số lần chuyển ngữ cảnh của cây tiến trình máy chủ."""

    def __init__(self, pid: int, interval: float = 1.0):
        super().__init__(daemon=True)
        self.proc, self.interval, self.samples = psutil.Process(pid), interval, []
        self._stop_evt = threading.Event()

    def _tree(self):
        try:
            return [self.proc, *self.proc.children(recursive=True)]
        except psutil.NoSuchProcess:
            return []

    def run(self) -> None:
        for p in self._tree():
            p.cpu_percent(None)
        while not self._stop_evt.wait(self.interval):
            cpu = rss = ctx = 0.0
            for p in self._tree():
                try:
                    cpu += p.cpu_percent(None)
                    rss += p.memory_info().rss
                    c = p.num_ctx_switches()
                    ctx += c.voluntary + c.involuntary
                except psutil.NoSuchProcess:
                    pass
            self.samples.append(dict(t=time.time(), cpu_percent=cpu, rss_mb=rss / 2**20, ctx_switches=ctx))

    def stop(self) -> dict:
        self._stop_evt.set()
        self.join()
        s = self.samples
        if not s:
            return {}
        ctx_rate = (s[-1]["ctx_switches"] - s[0]["ctx_switches"]) / max(len(s) - 1, 1) / self.interval
        return dict(cpu_percent_mean=sum(x["cpu_percent"] for x in s) / len(s),
                    rss_mb_max=max(x["rss_mb"] for x in s), ctx_switches_per_s=ctx_rate, samples=len(s))


def run_loadgen(url: str, rate: float, requests: int, connections: int, cores: list[int]) -> dict:
    proc = subprocess.Popen([which("node"), str(HERE / "loadgen.mjs"), "--url", url, "--rate", str(rate),
                             "--requests", str(requests), "--connections", str(connections)],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
    set_affinity(proc.pid, cores)
    out, err = proc.communicate()
    if proc.returncode != 0:
        raise BenchError(f"loadgen lỗi: {err.strip()}")
    return json.loads(out.strip().splitlines()[-1])


def plan(args) -> dict:
    spec = RUNTIMES[args.runtime]
    server_cores, load_cores = split_cores()
    if args.server_cores:
        server_cores = parse_cores(args.server_cores)
    if args.load_cores:
        load_cores = parse_cores(args.load_cores)
    return dict(runtime=args.runtime, ten=getattr(args, "ten", args.runtime), port=spec["port"], url=f"http://127.0.0.1:{spec['port']}/work",
                rate=args.rate, requests=args.requests, connections=args.connections,
                expected_duration_s=round(args.requests / args.rate, 1),
                server_cores=server_cores, load_cores=load_cores,
                env=dict(CPU_ITERS=args.cpu_iters, IO_MS=args.io_ms, PAYLOAD=args.payload))


def bench(args) -> dict:
    p = plan(args)
    raise_open_files()
    if args.runtime == "loom":
        build_spring()
    cmd = server_command(args.runtime)
    which("node")
    if not port_free(p["port"]):
        raise BenchError(f"Cổng {p['port']} đang bị dùng; tắt máy chủ cũ trước.")
    env = {**os.environ, "PORT": str(p["port"]), **{k: str(v) for k, v in p["env"].items()}}
    log = None
    if args.debug:
        args.out.mkdir(parents=True, exist_ok=True)
        log = open(args.out / f"{args.runtime}_server.log", "w", encoding="utf-8")
        print(f"[debug] lệnh: {' '.join(cmd)}  | log máy chủ: {log.name}", flush=True)
    proc = subprocess.Popen(cmd, cwd=HERE, env=env, stdout=log or subprocess.DEVNULL,
                            stderr=subprocess.STDOUT if log else subprocess.DEVNULL)
    try:
        set_affinity(proc.pid, p["server_cores"])
        print(f"[1/4] Bật {args.runtime} (PID {proc.pid}), chờ sẵn sàng...", flush=True)
        wait_ready(p["url"], proc)
        print(f"[2/4] Đo S_cpu bằng {args.scpu_n} request tuần tự...", flush=True)
        scpu = measure_scpu.measure(proc.pid, p["url"], n=args.scpu_n, warmup=args.scpu_n // 3)
        print(f"      S_cpu = {scpu['s_cpu_ms']:.3f} ms/request", flush=True)
        print(f"[3/4] Bắn {args.requests} request với {args.rate:g} req/s "
              f"(khoảng {p['expected_duration_s']} s)...", flush=True)
        mon = Monitor(proc.pid)
        mon.start()
        load = run_loadgen(p["url"], args.rate, args.requests, args.connections, p["load_cores"])
        res = mon.stop()
    finally:
        stop_tree(proc)
        if log:
            log.close()
    print("[4/4] Đã tắt máy chủ.", flush=True)
    return dict(plan=p, s_cpu=scpu, load=load, resources=res)


def save(result: dict, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    p = result["plan"]
    path = out_dir / f"{p['runtime']}_rate{p['rate']:g}_{time.strftime('%Y%m%d_%H%M%S')}.json"
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def result_vars(result: dict) -> dict:
    """Mọi biến mà dau_ra.toml dùng được ở mục [do_that]."""
    L, lat, r, p = result["load"], result["load"]["latency_ms"], result.get("resources", {}), result["plan"]
    return dict(runtime=p.get("ten", p["runtime"]), khoa=p["runtime"], rate=p["rate"], requests=L["requests"], ok=L["ok"], errors=L["errors"],
                connections=p["connections"], X=L["throughput_rps"], mean=lat["mean"], median=lat["median"],
                p95=lat["p95"], p99=lat["p99"], max=lat["max"], duration_s=L["duration_s"],
                S_cpu_ms=result["s_cpu"]["s_cpu_ms"], cpu_percent=r.get("cpu_percent_mean"),
                rss_mb=r.get("rss_mb_max"), ctx_per_s=r.get("ctx_switches_per_s"))


def summary(result: dict, cau_hinh: Path = CONFIG, debug: bool = False, csv_path: Path | None = None, anh=None) -> str:
    bang = BangKetQua("do_that", cau_hinh, debug=debug)
    v = result_vars(result)
    text = bang.tieu_de_text(v) + "\n" + bang.them(v)
    if csv_path:
        bang.ghi_csv(csv_path)
    for p in bang.ve_anh(anh) if anh else []:
        text += f"\nĐã lưu ảnh: {p}"
    return text


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runtime", choices=sorted(RUNTIMES))
    ap.add_argument("--rate", type=float, help="request/giây (mặc định: [runtime.<tên>] rate)")
    ap.add_argument("--requests", type=int, help=f"tổng request, tối đa {MAX_REQUESTS} (mặc định: [tham_so])")
    ap.add_argument("--connections", type=int, help=f"số kết nối tối đa của máy phát tải, tối đa {MAX_REQUESTS}")
    ap.add_argument("--server-cores", help="nhân cho máy chủ, ví dụ 0-3 (mặc định: nửa đầu)")
    ap.add_argument("--load-cores", help="nhân cho máy phát tải, ví dụ 4-7 (mặc định: nửa sau)")
    ap.add_argument("--scpu-n", type=int, default=600, help="số request tuần tự để đo S_cpu")
    ap.add_argument("--cpu-iters", type=int)
    ap.add_argument("--io-ms", type=int)
    ap.add_argument("--payload", type=int)
    ap.add_argument("--out", type=Path, default=HERE / "ket_qua")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cau-hinh", type=Path, default=CONFIG, help="file điều khiển đầu ra (dau_ra.toml)")
    ap.add_argument("--debug", action="store_true", help="ghi log máy chủ, in mọi biến kết quả")
    ap.add_argument("--anh", type=Path, help="thư mục lưu ảnh biểu đồ (mặc định: không vẽ)")
    a = ap.parse_args(argv)
    try:
        t, rt, m = doc_tham_so(a.cau_hinh), doc_runtime(a.cau_hinh, ca_tat=True)[a.runtime], doc_may(a.cau_hinh)
    except CauHinhLoi as e:
        ap.error(str(e))
    mac_dinh = dict(rate=rt["rate"], requests=t["requests"], connections=t["connections"], cpu_iters=t["cpu_iters"],
                    io_ms=round(t["D_io"] * 1000), payload=t["payload"],
                    server_cores=m["server_cores"], load_cores=m["load_cores"])
    for k, v in mac_dinh.items():
        if getattr(a, k) is None:
            setattr(a, k, v)
    a.ten = rt["ten"]
    if not 10 <= a.requests <= MAX_REQUESTS:
        ap.error(f"--requests phải trong khoảng 10..{MAX_REQUESTS}")
    if a.rate <= 0 or not 1 <= a.connections <= MAX_REQUESTS or a.scpu_n < 10:
        ap.error(f"--rate > 0, --connections trong 1..{MAX_REQUESTS}, --scpu-n >= 10")
    return a


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    args = parse_args(argv)
    if args.dry_run:
        print(json.dumps(plan(args), indent=2, ensure_ascii=False))
        return 0
    try:
        BangKetQua("do_that", args.cau_hinh)
        result = bench(args)
        path = save(result, args.out)
        print(summary(result, args.cau_hinh, args.debug, path.with_suffix(".csv"), args.anh))
    except CauHinhLoi as e:
        print(f"LỖI CẤU HÌNH: {e}", file=sys.stderr)
        return 1
    except BenchError as e:
        print(f"LỖI: {e}", file=sys.stderr)
        return 1
    print(f"Đã lưu: {path} (và .csv)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

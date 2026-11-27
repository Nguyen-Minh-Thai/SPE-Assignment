"""Cấu hình chung và bảng điểm: mỗi test đúng +1, sai -1 (bỏ qua: 0)."""
from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(os.environ.get("PKG_ROOT", Path(__file__).resolve().parents[1]))
BENCH = ROOT / "1_do_that"
SIM = ROOT / "2_mo_phong"
CALC = ROOT / "3_tinh_toan"
for p in (SIM, BENCH, CALC, ROOT / "0_dieu_khien"):
    sys.path.insert(0, str(p))


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_server(tool: str, script: str, **env):
    exe = shutil.which(tool)
    if exe is None:
        pytest.skip(f"chưa cài {tool}")
    port = free_port()
    full_env = {**os.environ, "PORT": str(port), **{k: str(v) for k, v in env.items()}}
    proc = subprocess.Popen([exe, script], cwd=BENCH, env=full_env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}/work"
    for _ in range(100):
        try:
            urllib.request.urlopen(url, timeout=2).read()
            return proc, port
        except OSError:
            time.sleep(0.1)
    proc.kill()
    raise RuntimeError(f"{script} không khởi động")


@pytest.fixture(scope="session")
def node_server():
    proc, port = start_server("node", "app_node.js", IO_MS=5, CPU_ITERS=200)
    yield port, proc
    proc.terminate()
    proc.wait(10)


@pytest.fixture(scope="session")
def bun_server():
    proc, port = start_server("bun", "app_bun.ts", IO_MS=5, CPU_ITERS=200)
    yield port, proc
    proc.terminate()
    proc.wait(10)


_score = {"passed": 0, "failed": 0, "skipped": 0}


def pytest_runtest_logreport(report):
    if report.when == "call":
        if report.passed:
            _score["passed"] += 1
        elif report.failed:
            _score["failed"] += 1
        elif report.skipped:
            _score["skipped"] += 1
    elif report.failed:
        _score["failed"] += 1
    elif report.skipped and report.when == "setup":
        _score["skipped"] += 1


def pytest_terminal_summary(terminalreporter):
    p, f, s = _score["passed"], _score["failed"], _score["skipped"]
    terminalreporter.write_sep("=", f"BẢNG ĐIỂM: đúng {p} (+{p}), sai {f} (-{f}), bỏ qua {s} -> ĐIỂM = {p - f}")

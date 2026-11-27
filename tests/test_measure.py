import os
import subprocess
import sys

import measure_scpu
from conftest import BENCH



def test_cross_platform_cpu_reading():
    src = (BENCH / "measure_scpu.py").read_text(encoding="utf-8")
    assert "import psutil" in src and "/proc" not in src


def test_measure_on_node(node_server):
    port, proc = node_server
    r = measure_scpu.measure(proc.pid, f"http://127.0.0.1:{port}/work", n=100, warmup=20)
    assert r["s_cpu_ms"] > 0 and r["median_light_ms"] >= 5


def test_bad_pid_cli_error():
    r = subprocess.run([sys.executable, "measure_scpu.py", "--pid", "999999", "--url", "http://x"],
                       cwd=BENCH, capture_output=True)
    assert r.returncode != 0

import json
import shutil
import socket
import subprocess
import sys

import pytest

import run_bench
from conftest import BENCH


def test_runtimes_exactly_node_bun_loom():
    assert set(run_bench.RUNTIMES) == {"node", "bun", "loom"}



def test_requests_cap():
    with pytest.raises(SystemExit):
        run_bench.parse_args(["node", "--requests", "20000"])


def test_connections_cap():
    with pytest.raises(SystemExit):
        run_bench.parse_args(["node", "--connections", "10001"])


@pytest.mark.parametrize("n", [2, 4, 16])
def test_split_cores_disjoint(n):
    a, b = run_bench.split_cores(n)
    assert a and b and not set(a) & set(b) and len(a) + len(b) == n


def test_dry_run_prints_plan():
    r = subprocess.run([sys.executable, "run_bench.py", "node", "--dry-run"], cwd=BENCH, capture_output=True,
                       text=True, encoding="utf-8")
    assert r.returncode == 0 and json.loads(r.stdout)["requests"] == 10000


def test_parse_cores_range_and_list():
    assert run_bench.parse_cores("0-3") == [0, 1, 2, 3] and run_bench.parse_cores("0,2,4") == [0, 2, 4]


def test_port_in_use_detected():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen()
    try:
        assert not run_bench.port_free(s.getsockname()[1])
    finally:
        s.close()


def test_missing_tool_friendly_error():
    with pytest.raises(run_bench.BenchError):
        run_bench.which("khong_ton_tai_123")


def test_full_run_node(tmp_path):
    if shutil.which("node") is None:
        pytest.skip("chưa cài node")
    rc = run_bench.main(["node", "--rate", "100", "--requests", "300", "--scpu-n", "30", "--out", str(tmp_path)])
    files = [p for p in tmp_path.glob("node_*.json") if not p.name.endswith(".bien.json")]
    data = json.loads(files[0].read_text(encoding="utf-8"))
    assert rc == 0 and data["load"]["ok"] == 300 and run_bench.port_free(8001)

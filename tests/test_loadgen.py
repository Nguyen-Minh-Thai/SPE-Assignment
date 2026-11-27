import json
import shutil
import subprocess

import pytest

from conftest import BENCH


def loadgen(*args):
    node = shutil.which("node")
    if node is None:
        pytest.skip("chưa cài node")
    r = subprocess.run([node, "loadgen.mjs", *map(str, args)], cwd=BENCH, capture_output=True, text=True, timeout=120)
    return r


@pytest.fixture(scope="module")
def result(node_server):
    port, _ = node_server
    r = loadgen("--url", f"http://127.0.0.1:{port}/work", "--rate", 200, "--requests", 1000)
    return json.loads(r.stdout)


def test_all_ok(result):
    assert result["ok"] == 1000


def test_rate_achieved(result):
    assert abs(result["throughput_rps"] - 200) / 200 < 0.1


def test_latency_at_least_io(result):
    assert result["latency_ms"]["median"] >= 5




def test_bad_path_counts_errors(node_server):
    port, _ = node_server
    r = json.loads(loadgen("--url", f"http://127.0.0.1:{port}/nope", "--rate", 200, "--requests", 50).stdout)
    assert r["errors"] == 50 and r["ok"] == 0


def test_requests_cap_10000():
    assert loadgen("--requests", 10001).returncode != 0



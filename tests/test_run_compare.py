import asyncio
import os
import subprocess
import sys

import pytest

import run_compare
from conftest import SIM


def test_default_requests_10000():
    assert run_compare.parse_args([]).requests == 10000


def test_requests_cap_enforced():
    with pytest.raises(SystemExit):
        run_compare.parse_args(["--requests", "10001"])


def test_invalid_rho_rejected():
    with pytest.raises(SystemExit):
        run_compare.parse_args(["--rho", "1.2"])


def test_exactly_three_runtimes():
    names = " ".join(r.name for r in run_compare.RUNTIMES).lower()
    assert len(run_compare.RUNTIMES) == 3 and "node" in names and "bun" in names and "loom" in names



def test_operation_done_count():
    assert asyncio.run(run_compare.operation(run_compare.RUNTIMES[2], 1, 10000, 0.02, 4000))["done"] == 10000


def test_main_open_prints_six_lines(capsys):
    lines = asyncio.run(run_compare.main(run_compare.parse_args(["--requests", "1000", "--reps", "1"])))
    assert len(lines) == 6


def test_cli_works_with_legacy_windows_encoding():
    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
    r = subprocess.run([sys.executable, "run_compare.py", "--requests", "500", "--reps", "1", "--closed", "10"],
                       cwd=SIM, env=env, capture_output=True, timeout=120)
    assert r.returncode == 0

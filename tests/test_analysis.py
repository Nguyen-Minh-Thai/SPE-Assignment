import math

import pytest

import analysis
import cong_thuc as impl
from model import Runtime

NODE = Runtime("Node", 1, 0.001)
LOOM = Runtime("Loom", 8, 0.001)


def test_switch_off_hides_theory(monkeypatch):
    monkeypatch.setattr(impl, "BAT_LY_THUYET", False)
    assert analysis.theory_response_time(NODE, 500, 0.02) is None and analysis.throughput_bound(NODE, None, 0.02) is None


def test_erlang_c_known_value():
    assert impl.erlang_c(3, 2.4) == pytest.approx(0.6472, abs=1e-4)


def test_mm1_formula():
    assert math.isclose(impl.theory_response_time(NODE, 500, 0.02), 0.001 / 0.5 + 0.02, rel_tol=1e-9)


def test_mmc_erlang_c_known_value():
    rt = Runtime("x", 3, 1.0)
    assert math.isclose(impl.theory_response_time(rt, 2.4, 0.0) - 1.0, 1.0787, abs_tol=1e-3)


def test_unstable_returns_none():
    assert impl.theory_response_time(NODE, 1000, 0.02) is None


def test_bound_open():
    assert impl.throughput_bound(LOOM, None, 0.02) == pytest.approx(8000)


def test_bound_closed_little():
    assert impl.throughput_bound(LOOM, 100, 0.02) == pytest.approx(100 / 0.021)



def test_ci95_known():
    m, h = analysis.ci95([1.0, 2.0, 3.0])
    assert m == 2.0 and h == pytest.approx(1.96 / math.sqrt(3))



@pytest.mark.parametrize("rt,rho", [(NODE, 0.5), (NODE, 0.85), (LOOM, 0.5), (LOOM, 0.85)])
def test_simulation_matches_theory(rt, rho):
    import asyncio
    from run_compare import operation
    lam = rho * rt.cpu / rt.S_cpu
    res = [asyncio.run(operation(rt, s, 10000, 0.02, lam)) for s in (1, 2, 3)]
    R = sum(r["R"] for r in res) / 3
    assert abs(R - impl.theory_response_time(rt, lam, 0.02)) / R < 0.05

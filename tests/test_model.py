import asyncio
import statistics

import pytest

from engine import Simulator
from model import Runtime, Server, Stats, closed_client, open_load, throughput

NODE = Runtime("Node", cpu=1, S_cpu=0.001)
LOOM = Runtime("Loom", cpu=8, S_cpu=0.001)


def simulate(rt=NODE, n=2000, lam=500.0, closed=0, seed=1, dio=0.02):
    async def main():
        sim = Simulator(seed)
        st = Stats(warmup_count=n // 10, target=n)
        srv = Server(sim, rt, dio, st)
        starters = [closed_client(sim, srv) for _ in range(closed)] if closed else [open_load(sim, srv, lam)]
        await sim.run(*starters)
        return sim, st, srv
    return asyncio.run(main())


@pytest.fixture(scope="module")
def node_open():
    return simulate()


def test_done_equals_target(node_open):
    assert node_open[1].done == 2000



def test_response_at_least_cpu_wait(node_open):
    st = node_open[1]
    assert all(r >= w for r, w in zip(st.R, st.W_cpu))



def test_throughput_close_to_lambda(node_open):
    assert abs(throughput(node_open[1]) - 500) / 500 < 0.08


def test_busy_never_exceeds_cpu(node_open):
    assert node_open[2].max_busy <= NODE.cpu


def test_fcfs_start_order_single_cpu(node_open):
    order = node_open[2].start_order
    assert order == sorted(order)



def test_closed_load_completes():
    assert simulate(closed=20, n=1000)[1].done == 1000


def test_more_cpu_lower_response():
    r1 = statistics.fmean(simulate(NODE, lam=850)[1].R)
    r8 = statistics.fmean(simulate(LOOM, lam=850)[1].R)
    assert r8 < r1


def test_loom_busy_up_to_8():
    assert 1 < simulate(LOOM, lam=6000, n=3000)[2].max_busy <= 8




def test_reproducible():
    a = simulate(seed=5, n=500)[1].R
    b = simulate(seed=5, n=500)[1].R
    assert a == b

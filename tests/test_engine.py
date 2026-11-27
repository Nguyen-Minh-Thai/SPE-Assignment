import asyncio

import pytest

from engine import CausalityError, Simulator


def run(coro):
    return asyncio.run(coro)


def test_hold_advances_clock():
    async def main():
        sim = Simulator(1)
        async def p():
            await sim.hold(2.5)
        await sim.run(p())
        return sim.now
    assert run(main()) == 2.5


def test_events_processed_in_time_order():
    async def main():
        sim, order = Simulator(1), []
        async def p(d):
            await sim.hold(d)
            order.append(d)
        await sim.run(p(3), p(1), p(2))
        return order
    assert run(main()) == [1, 2, 3]


def test_equal_times_fifo():
    async def main():
        sim, order = Simulator(1), []
        async def p(i):
            await sim.hold(1.0)
            order.append(i)
        await sim.run(*(p(i) for i in range(5)))
        return order
    assert run(main()) == [0, 1, 2, 3, 4]



def test_negative_delay_rejected():
    async def main():
        sim = Simulator(1)
        async def p():
            await sim.hold(-1)
        await sim.run(p())
    with pytest.raises(BaseException) as e:
        run(main())
    assert "CausalityError" in repr(e.value) or isinstance(e.value, CausalityError)



def test_child_exception_propagates():
    async def main():
        sim = Simulator(1)
        async def bad():
            await sim.hold(1)
            raise ValueError("x")
        await sim.run(bad())
    with pytest.raises(BaseException) as e:
        run(main())
    assert "ValueError" in repr(e.value)

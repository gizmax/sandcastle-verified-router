"""Offline replay of synthetic metrics through the installed Sandcastle optimizer."""

import asyncio

from sandcastle.engine.optimizer import SLO, CostLatencyOptimizer, ModelOption

from sandcastle_verified.shadow import ShadowMixin


class Replay(ShadowMixin, CostLatencyOptimizer):
    async def _get_performance_stats(self, *args):
        return []

    async def check_degradation(self, *args):
        return []


async def main():
    optimizer = Replay()
    for name, costs, pressure, expected in [
        ("agreement", [0.01, 0.02], 1, ("A", "A")),
        ("zero cost", [0, 0.02], 1, ("B", "A")),
        ("over budget", [0.12, 0.15], 1, ("B", None)),
        ("cold start", [None, None], 0, ("B", None)),
    ]:
        pool = [
            ModelOption(
                id=k,
                model=k,
                avg_quality=0.95,
                avg_cost=c,
                avg_latency=1,
                sample_count=0 if c is None else 20,
            )
            for k, c in zip("AB", costs)
        ]
        print(name, end=": ")
        observed = []
        optimizer.observe = observed.append
        original = await optimizer.select_model(
            "step", "demo", SLO(cost_max_usd=0.05), pool, pressure
        )
        print(observed[0])
        assert (original.selected_option.id, observed[0].strict) == expected
        assert original.selected_option.id == observed[0].original


if __name__ == "__main__":
    asyncio.run(main())

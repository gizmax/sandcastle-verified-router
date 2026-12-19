"""One approval boundary and one stricter shadow decision, using local fixtures."""

import asyncio
from pathlib import Path

from sandcastle.engine.optimizer import SLO, ModelOption

from examples.replay import Replay
from sandcastle_verified.compiler import compile_policy

here = Path(__file__).parent / "policies"


async def demo():
    spending = compile_policy((here / "spend.cs.txt").read_text())
    for cents in (10000, 10001, 10002):
        decision = spending.decide(
            committed_cents=39999,
            order_cents=cents,
            sensitive=True,
            in_eu=True,
            approved=False,
        )
        print(f"EUR {cents / 100:.2f} -> {decision}")

    optimizer = Replay()
    optimizer.shadow_policy = compile_policy((here / "route.en.txt").read_text())
    results = []
    optimizer.observe = results.append
    model = ModelOption(
        id="A",
        model="demo",
        avg_quality=0.95,
        avg_cost=0.06,
        avg_latency=1,
        sample_count=10,
    )
    decision = await optimizer.select_model(
        "step", "example", SLO(cost_max_usd=0.2), [model]
    )
    (comparison,) = results
    assert decision.selected_option.id == comparison.original == "A"
    assert comparison.strict is None
    print(comparison)


if __name__ == "__main__":
    asyncio.run(demo())

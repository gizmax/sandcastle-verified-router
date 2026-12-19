"""Enumerate ordered synthetic pools and compare both policies on identical data."""

import asyncio
import csv
from itertools import combinations, product
from pathlib import Path

from sandcastle.engine.optimizer import SLO, ModelOption

from examples.replay import Replay

HERE = Path(__file__).parent
# Cost in cents, quality in percent, latency in milliseconds.
STATES = [
    (0, 95, 1000),
    (1, 95, 1000),
    (3, 95, 1000),
    (5, 90, 3000),
    (8, 95, 1000),
    (2, 89, 1000),
    (2, 95, 3001),
]


async def measure(router, cap, missing, states=STATES):
    total = refused = costly = different = cheaper = savings = original_cost = 0
    for hidden in combinations(range(3), missing):
        visible = [i for i in range(3) if i not in hidden]
        for data in product(states, repeat=len(visible)):
            known = dict(zip(visible, data))
            pool = []
            for i in range(3):
                c, q, t = known.get(i, (None, None, None))
                pool.append(
                    ModelOption(
                        id=str(i),
                        model=str(i),
                        avg_cost=c / 100 if c is not None else None,
                        avg_quality=q / 100 if q is not None else None,
                        avg_latency=t / 1000 if t is not None else None,
                        sample_count=20 if i in known else 0,
                    )
                )
            results = []
            router.observe = results.append
            baseline = await router.select_model(
                "test",
                "offline",
                SLO(
                    cost_max_usd=cap / 100,
                    quality_min=0.9,
                    latency_max_seconds=3,
                    optimize_for="cost",
                ),
                pool,
                1.0,
            )
            (obs,) = results
            assert obs.original == baseline.selected_option.id
            valid = {
                i: c
                for i, (c, q, t) in known.items()
                if c <= cap and q >= 90 and t <= 3000
            }
            expected = str(min(valid, key=valid.get)) if valid else None
            if obs.strict != expected:
                raise RuntimeError((known, obs, expected))
            total += 1
            base = int(obs.original)
            refused += obs.strict is None
            costly += base not in valid
            if obs.strict is not None and base in valid:
                different += obs.original != obs.strict
                delta = valid[base] - valid[int(obs.strict)]
                cheaper += delta > 0
                savings += delta
                original_cost += valid[base]
    return (
        cap,
        missing,
        total,
        refused,
        costly,
        different,
        cheaper,
        savings,
        original_cost,
    )


async def main():
    router = Replay()
    rows = [await measure(router, cap, 0) for cap in (0, 1, 3, 5, 8)]
    rows.extend([await measure(router, 5, k) for k in (1, 2, 3)])
    control = await measure(router, 5, 0, STATES[1:])
    assert control[2:8] == (216, 27, 27, 0, 0, 0)
    print("Positive-price control", control)
    with (HERE / "results.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(
            [
                "cap_cents",
                "missing",
                "pools",
                "refusals",
                "baseline_ineligible",
                "different_both_eligible",
                "cheaper",
                "saved_cents",
                "baseline_cents_both_eligible",
            ]
        )
        writer.writerows(rows)


if __name__ == "__main__":
    asyncio.run(main())

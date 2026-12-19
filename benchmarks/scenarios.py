"""Reproducible differential check against an independent sorting oracle."""

import random
import sys
import time

from sandcastle_verified import Model, Policy, route


def check(n):
    rng = random.Random(20261219)
    policy = Policy(50, 900000, 3000, frozenset({"EU"}), True, frozenset({"3"}))
    start = time.monotonic()
    refusals = 0
    for case in range(n):
        rows = [
            Model(
                str(i),
                rng.choice((None, 0, 49, 50, 51)),
                rng.choice((899999, 900000, 950000)),
                rng.choice((2999, 3000, 3001)),
                rng.choice(("EU", "US")),
                rng.choice((True, False)),
            )
            for i in range(rng.randrange(7))
        ]
        valid = sorted(
            (m.cost_micros, i, m.id)
            for i, m in enumerate(rows)
            if i != 3
            and m.region == "EU"
            and m.handles_sensitive
            and m.cost_micros in (0, 49, 50)
            and m.quality_ppm != 899999
            and m.latency_ms != 3001
        )
        expected = valid[0][2] if valid else None
        actual = route(rows, policy).model
        if actual != expected:
            raise AssertionError((case, rows, expected, actual))
        refusals += actual is None
    print(
        f"{n:,} cases, {refusals:,} refusals, 0 differences, {time.monotonic() - start:.2f}s including generation"
    )


if __name__ == "__main__":
    check(int(sys.argv[1]) if len(sys.argv) > 1 else 1_000_000)

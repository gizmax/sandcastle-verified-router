import asyncio
import sys
import unittest
from types import SimpleNamespace as NS

from sandcastle_verified import MAX, Model, Policy, route
from sandcastle_verified.shadow import ShadowMixin

p = Policy(50, 90, 3000)
a = Model("A", 50, 90, 3000)
b = Model("B", 0, 100, 10)


class Routing(unittest.TestCase):
    def test_bounds_and_empty(self):
        self.assertEqual(route([a], p).model, "A")
        self.assertEqual(route([], p).reason, "NO_ELIGIBLE_MODEL")
        for record in [
            (51, 90, 3000),
            (50, 89, 3000),
            (50, 90, 3001),
            (None, 90, 1),
            (0, None, 1),
            (0, 90, None),
        ]:
            self.assertIsNone(route([Model("x", *record)], p).model)

    def test_zero_and_ties(self):
        self.assertEqual(route([a, b], p).model, "B")
        self.assertEqual(route([b, Model("C", 0, 100, 0)], p).model, "B")

    def test_permissions(self):
        strict = Policy(50, 90, 3000, frozenset({"EU"}), True, frozenset({"X"}))
        for candidate in [
            b,
            Model("X", 0, 90, 0, "EU", True),
            Model("Y", 0, 90, 0, "US", True),
            Model("Z", 0, 90, 0, "EU"),
        ]:
            self.assertIsNone(route([candidate], strict).model)
        self.assertEqual(route([Model("P", 0, 90, 0, "EU", True)], strict).model, "P")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            route([a, a], p)
        for cost in [-1, MAX, True, float("nan")]:
            with self.assertRaises(ValueError):
                Model("X", cost, 0, 0)
        with self.assertRaises(ValueError):
            Policy(10, 1000001, 10)
        with self.assertRaises(ValueError):
            Policy(10, 0, 10, "EU")

    def test_mismatch(self):
        with self.assertRaises(RuntimeError):
            route([a], p, command=[sys.executable, "-c", "print(0)"])


class Fixture:
    def _enrich_pool(self, pool, stats):
        return pool

    async def select_model(
        self, step_id, workflow_name, slo, model_pool, budget_pressure
    ):
        self._enrich_pool(model_pool, [])
        await asyncio.sleep(0)
        return NS(selected_option=model_pool[0])


class Observer(ShadowMixin, Fixture):
    def __init__(self):
        self.results = {}

    def observe(self, comparison):
        self.results[comparison.original] = comparison.strict


class Shadow(unittest.IsolatedAsyncioTestCase):
    async def test_parallel_snapshots_and_conservative_rounding(self):
        observer = Observer()
        slo = NS(cost_max_usd=0.05, quality_min=0.9, latency_max_seconds=3)
        rows = [
            NS(id=str(i), avg_cost=c, avg_quality=0.9, avg_latency=3)
            for i, c in enumerate([0.05, 0.05000001])
        ]
        actual = await asyncio.gather(
            *(observer.select_model("s", "w", slo, [m]) for m in rows)
        )
        self.assertEqual(observer.results, {"0": "0", "1": None})
        for d, m in zip(actual, rows):
            self.assertIs(d.selected_option, m)

    async def test_shadow_exception_preserves_original(self):
        m = NS(id="raw")
        with self.assertLogs("sandcastle_verified.shadow", level="WARNING"):
            d = await Observer().select_model("s", "w", None, [m])
        self.assertIs(d.selected_option, m)

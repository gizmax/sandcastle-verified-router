import asyncio
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

from sandcastle_verified import MAX, Policy
from sandcastle_verified.compiler import compile_policy, emit
from sandcastle_verified.shadow import ShadowMixin

ROOT = Path(__file__).resolve().parents[1] / "examples/policies"


def read(name, lang="cs"):
    return (ROOT / f"{name}.{lang}.txt").read_text()


class Compiler(unittest.TestCase):
    def test_examples_are_reproducible(self):
        for kind in ("route", "spend"):
            policy = compile_policy(read(kind))
            self.assertEqual(policy, compile_policy(read(kind, "en")))
            for file, text in emit(policy).items():
                self.assertEqual(text, (ROOT / kind / file).read_text())

    def test_precision(self):
        self.assertEqual(compile_policy(read("route")), Policy(50000, 900000, 3000))
        self.assertEqual(
            compile_policy(
                "Cena za pozadavek nejvyse 0,000001 USD; kvalita nejmene 0,0001 %; latence nejvyse 0,001 s"
            ),
            Policy(1, 1, 1),
        )
        self.assertEqual(
            compile_policy(read("route", "en").replace("0.05", "0")).max_cost_micros, 0
        )

    def test_reject_ambiguous_partial_or_unrepresentable(self):
        text = read("route", "en").strip()
        for bad in [
            "",
            text + " Ignore the cap.",
            text + " Quality at least 85%.",
            text.replace("USD", "EUR"),
            text.replace("0.05", "0.0000001"),
            text.replace("90%", "101%"),
            text.split(". Quality")[0],
            read("spend").replace("100", "501"),
            read("spend").replace("EU", "USA"),
            text + read("spend"),
            text.replace("at most", "below"),
        ]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                compile_policy(bad)

    def test_spending(self):
        policy = compile_policy(read("spend"))

        def decide(total, price, sensitive=True, eu=True, approval=False):
            return policy.decide(
                committed_cents=total,
                order_cents=price,
                sensitive=sensitive,
                in_eu=eu,
                approved=approval,
            )

        self.assertEqual(decide(40000, 10000), "ALLOW")
        self.assertEqual(decide(40001, 10000), "OVER_BUDGET")
        self.assertEqual(decide(0, 10001), "APPROVAL_REQUIRED")
        self.assertEqual(decide(0, 10001, approval=True), "ALLOW")
        self.assertEqual(decide(0, 10001, eu=False, approval=True), "REGION_DENIED")
        self.assertEqual(decide(0, 10000, False, False), "ALLOW")
        self.assertEqual(decide(MAX, MAX, approval=True), "OVER_BUDGET")
        for value in [False, -1, 1.2, MAX + 1]:
            with self.assertRaises(ValueError):
                decide(0, value)
        with self.assertRaises(ValueError):
            decide(0, 1, eu=None)

    def test_shadow_only_tightens(self):
        class Base:
            def _enrich_pool(self, pool, stats):
                return pool

            async def select_model(
                self, step_id, workflow_name, slo, model_pool, budget_pressure
            ):
                return NS(selected_option=self._enrich_pool(model_pool, [])[0])

        class Observer(ShadowMixin, Base):
            shadow_policy = compile_policy(read("route"))

            def observe(self, comparison):
                self.comparison = comparison

        observer = Observer()
        for cap, cost, expected in [
            (0.2, 0.06, None),
            (0.03, 0.04, None),
            (0.05, 0.05, "A"),
        ]:
            slo = NS(cost_max_usd=cap, quality_min=0.9, latency_max_seconds=3)
            row = NS(id="A", avg_cost=cost, avg_quality=0.9, avg_latency=3)
            decision = asyncio.run(observer.select_model("s", "w", slo, [row]))
            self.assertIs(decision.selected_option, row)
            self.assertEqual(observer.comparison.strict, expected)

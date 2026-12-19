"""Optional mixin for the Sandcastle CostLatencyOptimizer. No global patches."""

import asyncio
import logging
from contextvars import ContextVar
from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal

from . import Model, Policy, route

log = logging.getLogger(__name__)
_snapshot = ContextVar("router_snapshot", default=None)


def _units(x, scale, rounding):
    if x is None:
        return None
    d = Decimal(str(x))
    if not d.is_finite() or d < 0:
        raise ValueError("Non-finite or negative metric")
    return int((d * scale).to_integral_value(rounding=rounding))


@dataclass(frozen=True)
class Comparison:
    original: str
    strict: str | None
    reason: str
    backend: str


class ShadowMixin:
    """Place before CostLatencyOptimizer in the MRO. Override observe to collect results."""

    shadow_command = None
    shadow_policy: Policy | None = None

    def _enrich_pool(self, pool, stats):
        enriched = super()._enrich_pool(pool, stats)
        if _snapshot.get() is not None:
            _snapshot.set(tuple(enriched))
        return enriched

    def observe(self, comparison):
        log.info("Router shadow: %s", comparison)

    async def select_model(
        self, step_id, workflow_name, slo, model_pool, budget_pressure=0.0
    ):
        token = _snapshot.set(())
        try:
            decision = await super().select_model(
                step_id, workflow_name, slo, model_pool, budget_pressure
            )
            try:
                policy = Policy(
                    _units(slo.cost_max_usd, 10**6, ROUND_FLOOR),
                    _units(slo.quality_min, 10**6, ROUND_CEILING),
                    _units(slo.latency_max_seconds, 1000, ROUND_FLOOR),
                )
                if self.shadow_policy is not None:
                    extra = self.shadow_policy
                    policy = Policy(
                        min(policy.max_cost_micros, extra.max_cost_micros),
                        max(policy.min_quality_ppm, extra.min_quality_ppm),
                        min(policy.max_latency_ms, extra.max_latency_ms),
                        extra.regions,
                        extra.sensitive,
                        extra.blocked,
                    )
                options = [
                    Model(
                        m.id,
                        _units(m.avg_cost, 10**6, ROUND_CEILING),
                        _units(m.avg_quality, 10**6, ROUND_FLOOR),
                        _units(m.avg_latency, 1000, ROUND_CEILING),
                    )
                    for m in _snapshot.get()
                ]
                if len(options) != len(model_pool):
                    raise ValueError("Incompatible Sandcastle snapshot")
                candidate = await asyncio.to_thread(
                    route, options, policy, command=self.shadow_command
                )
                self.observe(
                    Comparison(
                        decision.selected_option.id,
                        candidate.model,
                        candidate.reason,
                        candidate.backend,
                    )
                )
            except Exception:
                log.warning("Shadow comparison unavailable", exc_info=True)
            return decision
        finally:
            _snapshot.reset(token)

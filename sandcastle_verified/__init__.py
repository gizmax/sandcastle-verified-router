"""Strict, deterministic routing over a caller-supplied snapshot."""

import subprocess
from collections.abc import Sequence
from dataclasses import dataclass

MAX = 2**64 - 1


def _check(value, maximum=MAX):
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError(f"Expected an integer in [0, {maximum}]")


@dataclass(frozen=True)
class Policy:
    max_cost_micros: int
    min_quality_ppm: int
    max_latency_ms: int
    regions: frozenset[str] | None = None
    sensitive: bool = False
    blocked: frozenset[str] = frozenset()

    def __post_init__(self):
        _check(self.max_cost_micros, MAX - 1)
        _check(self.min_quality_ppm, 1_000_000)
        _check(self.max_latency_ms)
        if type(self.sensitive) is not bool:
            raise ValueError("Invalid sensitivity")
        for group in (
            self.blocked,
            self.regions if self.regions is not None else frozenset(),
        ):
            if not isinstance(group, frozenset) or not all(
                type(x) is str and x for x in group
            ):
                raise ValueError("Expected a frozenset of nonempty strings")


@dataclass(frozen=True)
class Model:
    id: str
    cost_micros: int | None
    quality_ppm: int | None
    latency_ms: int | None
    region: str | None = None
    handles_sensitive: bool = False

    def __post_init__(self):
        if (
            type(self.id) is not str
            or not self.id
            or type(self.handles_sensitive) is not bool
        ):
            raise ValueError("Invalid model metadata")
        if self.region is not None and (
            type(self.region) is not str or not self.region
        ):
            raise ValueError("Invalid region")
        for x, limit in (
            (self.cost_micros, MAX - 1),
            (self.quality_ppm, 1_000_000),
            (self.latency_ms, MAX),
        ):
            if x is not None:
                _check(x, limit)


@dataclass(frozen=True)
class Decision:
    model: str | None
    reason: str
    backend: str


def _allowed(m, p):
    return (
        m.id not in p.blocked
        and (p.regions is None or m.region in p.regions)
        and (not p.sensitive or m.handles_sensitive)
        and None not in (m.cost_micros, m.quality_ppm, m.latency_ms)
    )


def route(
    models: Sequence[Model], policy: Policy, *, command: Sequence[str] | None = None
) -> Decision:
    """Optionally require the external executable to agree. No fallback on errors."""
    models = tuple(models)
    if len({m.id for m in models}) != len(models):
        raise ValueError("Duplicate model ID")
    best = MAX
    winner = 0
    args = [policy.max_cost_micros, policy.min_quality_ppm, policy.max_latency_ms]
    for i, m in enumerate(models, 1):
        allowed = _allowed(m, policy)
        if command is not None:
            args.extend(
                (
                    int(allowed),
                    m.cost_micros or 0,
                    m.quality_ppm or 0,
                    m.latency_ms or 0,
                )
            )
        if (
            allowed
            and m.cost_micros <= policy.max_cost_micros
            and m.quality_ppm >= policy.min_quality_ppm
            and m.latency_ms <= policy.max_latency_ms
            and m.cost_micros < best
        ):
            best, winner = m.cost_micros, i
    if command is not None:
        if not command or isinstance(command, (str, bytes)):
            raise ValueError("Pass a trusted executable as a sequence")
        proc = subprocess.run(
            [*command, *map(str, args)],
            check=True,
            timeout=10,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
        )
        if proc.stdout.strip() != str(winner):
            raise RuntimeError("External router disagreed or returned malformed output")
    return Decision(
        models[winner - 1].id if winner else None,
        "LOWEST_COST" if winner else "NO_ELIGIBLE_MODEL",
        "cross-checked" if command is not None else "python",
    )

# Sandcastle Verified Router

An experimental cost router for [Sandcastle](https://github.com/gizmax/Sandcastle). What should an agent do when every available model exceeds its budget? This pilot returns `NO_ELIGIBLE_MODEL` and lets you compare that decision with Sandcastle's existing behavior.

**Verification status** — The Python reference and offline shadow replay work. Six contracts are written in [Rattle](rattle/policy/src/lib.rt). Their proof-enabled build is pending. The project name describes the goal. Do not rely on this prototype for enforcement.

## [Verified Policy Compiler · Czech and English](examples/policies/README.md)

Turn a supported sentence into a reviewable policy, an AnTT theorem and a Rattle function. [Both example specifications passed standalone AnTT checks](examples/policies/check.log). Increasing one limit by a single microdollar made the proof fail. Executable verification is pending.

```sh
python -m sandcastle_verified.compiler examples/policies/spend.en.txt
```

## [Study · When should an AI router decline a request?](study/README.md)

At a five-cent cap, the pilot declined 27 of 343 synthetic pools. The entire price difference disappeared in a control without zero-price options. [Read the method, trade-offs and limits](study/README.md).

[![Decision comparison for 343 synthetic model pools](study/decisions.png)](study/README.md)

## Try a decision

Use Python 3.11+ from the repository root. The reference router has no runtime dependencies.

```python
from sandcastle_verified import Model, Policy, route

policy = Policy(
    max_cost_micros=50_000,
    min_quality_ppm=900_000,
    max_latency_ms=3000,
    regions=frozenset({"EU"}),
    sensitive=True,
)
models = [
    Model("remote", 10_000, 980_000, 800, "US", True),
    Model("local", 0, 920_000, 1500, "EU", True),
    Model("premium", 60_000, 990_000, 500, "EU", True),
]
assert route(models, policy).model == "local"
assert route([models[0], models[2]], policy).reason == "NO_ELIGIBLE_MODEL"
```

Costs are microdollars, quality is parts per million and latency is milliseconds. Bounds are inclusive. Zero is a valid cost. Equal prices preserve input order. Unknown metrics disqualify an option. Duplicate IDs and invalid numbers raise errors. Use `blocked` for option IDs. Costs must be below 2⁶⁴ − 1, which represents the empty selection internally.

## Compare with Sandcastle

In a Python environment containing Sandcastle, run `PYTHONPATH=. python examples/replay.py`. The example uses the real optimizer with synthetic local inputs. It replaces the history and degradation lookups. No database or provider calls are needed.

| Scenario | Sandcastle choice | Strict cost choice |
| --- | --- | --- |
| Both within budget | A | A |
| A costs zero, B costs $0.02, critical budget pressure | B | A |
| Both exceed $0.05 | B | Refuse |
| No cost history | B | Refuse |

These observations apply to the tested [optimizer revision](https://github.com/gizmax/Sandcastle/blob/17600b0d9e212afa731187104b897bb42c7a9d34/src/sandcastle/engine/optimizer.py) and these exact fixtures. A difference can be intentional. The strict route always minimizes cost, even when the baseline prefers a different objective.

For opt-in comparisons, put `ShadowMixin` from [shadow.py](sandcastle_verified/shadow.py) before `CostLatencyOptimizer` in a subclass and use that instance in your experiment. Override `observe` to collect comparisons. It captures the enriched pool per async context, rounds conservatively and returns the original decision even if comparison fails. Observation adds latency. The adapter uses the three SLO metrics only. Region and sensitive-data declarations are available in the standalone API. No production workflow is modified.

## What the proof covers

For each candidate, the Rattle function specifies permission, price, quality, latency and strict price improvement as necessary conditions for replacement. Its sixth clause requires replacement when all five conditions hold. [AnTT](rattle/policy/proofs/Lib.antt) supplies the default tactic.

The host computes permission from declared metadata and metric availability. The driver iterates over candidates. These contracts do not prove the host's data, conversions, whole-list optimality, future bills, actual data location or provider behavior. The [upstream research preview](https://github.com/anthropics/rattle/blob/main/rattle/docs/THREAT_MODEL.md) requires trusted sources and caches.

## Reproduce the checks

```sh
python -m unittest discover -s tests -v
PYTHONPATH=. python benchmarks/scenarios.py
PYTHONPATH=. python scripts/check_logic.py
```

The seeded million-case check compares Python with a sorting oracle. The last command requires rustc and compares 128 decisions with a Rust-compatible translation of the executable logic that removes contracts. Neither check establishes a Rattle proof.

[Initial GitHub Actions run](https://github.com/gizmax/sandcastle-verified-router/actions/runs/50416471048) passed all seven tests and 128 compatibility checks. The million-case run produced 842,717 refusals and zero differences from the oracle. This distribution comes from synthetic boundary cases and does not estimate a real rejection rate.

### Rattle on x86-64 Linux

Build [upstream revision 3237c149](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle) first. Set `RATTLE_ROOT` to its inner directory containing `build/rattle` and `MODULE.bazel`. Use a fresh package directory.

```sh
mkdir "$RATTLE_ROOT/sandcastle_router" &&
  cp -R rattle/policy rattle/router "$RATTLE_ROOT/sandcastle_router/"
check="$PWD/scripts/check-rattle.sh"
(cd "$RATTLE_ROOT" && bash "$check")
PYTHONPATH=. python scripts/check_logic.py "$RATTLE_ROOT/bazel-bin/sandcastle_router/router/router"
```

Inspect the Bazel output for axioms and exclusions. The script builds both targets with proofs enabled and checks four CLI cases. Pass `command=["/absolute/path/to/router"]` to `route` or set the observer's `shadow_command` to require matching external output. A failed process or disagreement raises an error in the standalone API. Only integers leave the Python process. The CLI accepts cap, quality floor and deadline followed by groups of permission bit, cost, quality and latency. It prints a one-based index or zero for refusal.

Apple Silicon users can run the Linux build via [rattle-macos](https://github.com/gizmax/rattle-skill/blob/main/MACOS.md). The resulting executable targets Linux x86-64.

## License

[Apache 2.0](LICENSE). Sandcastle and Rattle are separate projects with their own licenses.

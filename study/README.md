# When should an AI router decline a request?

**Sandcastle Verified Router · Experimental study 01 · December 2026**

A workflow has three models to choose from. One exceeds the budget, one misses the minimum quality score and one is too slow. Should the workflow continue?

In our offline replay, Sandcastle picked a fallback in every such case. The strict policy returned an explicit refusal in **27 of 343 pools** at a five-cent cap. The other 316 pools all had at least one eligible model. The strict router selected one in every case.

![Decision breakdown at a five-cent cap. Same choice in 226 pools, cheaper choice in 90, refusal in 27.](decisions.png)

**The strongest use case is a workflow where exceeding a stated limit is worse than pausing.** A refusal gives the caller a chance to defer work, ask for a policy exception or request better measurements. An interactive assistant might reasonably prioritize an immediate answer instead.

[Source data](results.csv) · [Experiment](measure.py) · [Chart generator](charts.py) · [Router](../sandcastle_verified/__init__.py)

## How the router works

The pilot makes one decision per workflow step. It compares a snapshot of model options with a policy. It never calls an AI provider.

```mermaid
flowchart TD
    A["One snapshot of model metrics"] --> B["Sandcastle optimizer"]
    A --> C["Strict policy"]
    B --> D["Original decision continues"]
    C --> E{"Any eligible models?"}
    E -->|Yes| F["Lowest price, first on ties"]
    E -->|No| G["NO_ELIGIBLE_MODEL"]
    F --> H["Shadow comparison"]
    G --> H
    B --> H
```

1. **Capture the same inputs.** The [shadow adapter](../sandcastle_verified/shadow.py) observes the enriched pool inside Sandcastle. It isolates concurrent calls and returns the original decision even if the comparison fails. It adds time to the call.
2. **Normalize the measurements.** Convert costs to microdollars, quality to parts per million and latency to milliseconds. Round costs and latency up and quality down. Round thresholds in the opposite direction. A missing metric disqualifies the option.
3. **Filter and select.** Accept exact limits. Replace the current winner only when an eligible candidate is strictly cheaper. Equal prices preserve input order. Zero is a valid price.
4. **Report the difference.** Record the baseline ID, shadow ID or refusal, reason and backend. Any enforcement decision remains with the caller. The study uses only the three numeric constraints. The standalone API can also check declared regions, sensitive-data permission and blocked IDs.

### A worked example

Assume a 5¢ cap, a quality floor of 90% and a 3,000 ms deadline.

| Option | Average price | Quality | Latency | Strict decision |
| --- | ---: | ---: | ---: | --- |
| A | 8¢ | 95% | 1,000 ms | Over budget |
| B | 2¢ | 89% | 1,000 ms | Below quality floor |
| C | 2¢ | 95% | 3,001 ms | Too slow |

Sandcastle's fallback sorts by price and takes the middle entry, C. The pilot declines. Reduce C's latency by just one millisecond and it qualifies. This is a decision about supplied historical averages. A future call can still take longer or cost more.

## What changes when data is missing?

![Strict selection rate rises from 37.0 percent at zero cents to 97.7 percent at eight cents. At five cents, missing one option reduces coverage to 81.6 percent.](coverage.png)

At five cents, four of seven profiles qualify. Three fail, so exactly 3³ = 27 ordered pools have no eligible option. Raising the cap to eight cents removes price as a blocker. Eight pools still fail because all three options miss the quality or latency limit.

| Options missing all metrics | Pools | Strict selections | Strict refusals | Baseline choices failing the strict rule |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 343 | 316 | 27 | 27 |
| 1 | 147 | 120 | 27 | 37 |
| 2 | 21 | 12 | 9 | 11 |
| 3 | 1 | 0 | 1 | 1 |

With one unknown option, **10 of 147 pools** had an eligible alternative that the baseline passed over for an option with missing data. In the other 27 disagreements about eligibility, no known option qualified. These cases call for different responses. Route to the known option in the first case. Collect evidence or ask for an exception in the second.

## Where did the price difference come from?

![The 316 mutually eligible selections totalled 7.05 dollars under Sandcastle and 4.59 dollars under the strict policy.](cost.png)

The **34.9% difference disappeared when we removed zero-price profiles**. This is a useful regression case, not a forecast of savings.

Under critical budget pressure, the tested [Sandcastle selector](https://github.com/gizmax/Sandcastle/blob/17600b0d9e212afa731187104b897bb42c7a9d34/src/sandcastle/engine/optimizer.py#L147-L166) sorts using `avg_cost or float("inf")`. In Python, zero takes the same branch as a missing value. A positive eligible price can therefore outrank a known zero. The pilot treats those inputs separately.

We repeated the comparison over all 216 ordered pools made from the six positive-price profiles. Both routers selected the same option in all 189 mutually eligible pools, totaling $4.59 each. The remaining 27 still triggered fallback versus refusal. A small Python change could address the price issue by testing explicitly for missing values. Rattle's potential benefit is making the selection rule checkable as the implementation evolves.

All prices are synthetic. We count each mutually eligible pool once and exclude refusals from both totals. A zero marginal API price need not imply zero hardware, energy or operating cost.

## What does Rattle add?

The [Rattle function](../rattle/policy/src/lib.rt) examines a single candidate and the best price seen so far. Its six contracts require permission, price within budget, sufficient quality, acceptable latency and a strict price improvement whenever it replaces the winner. The sixth clause requires replacement when all five conditions hold. That last clause rules out a trivial implementation that always declines.

| Evidence | Status | Scope |
| --- | --- | --- |
| Exhaustive small grid | Passed | Python shadow policy against a separate minimum-price calculation for each enumerated pool |
| [Million-case check](../benchmarks/scenarios.py) | Passed | Seeded synthetic Python inputs against a sorting oracle |
| [128 compatibility cases](../scripts/check_logic.py) | Passed | Rust-compatible executable logic with contracts removed |
| Proof-enabled Rattle build | Pending | Six obligations on one replacement decision |

The charts compare **two policies in Python**. They measure neither Rattle execution speed nor the effect of formal verification on price. Even a successful per-candidate proof would leave the input adapter, permission calculation, full selection loop and actual provider behavior outside those six claims.

## Method and reproduction

We used [Sandcastle revision 17600b0](https://github.com/gizmax/Sandcastle/tree/17600b0d9e212afa731187104b897bb42c7a9d34) with the [offline replay class](../examples/replay.py). It runs the original selection logic and substitutes empty history and degradation lookups. We set budget pressure to 1.0, selected the cost objective and assigned 20 samples to each known option. Every pool has three distinct IDs. Each ID independently takes one of seven profiles, with repeats allowed.

| Profile | Price | Quality | Latency |
| --- | ---: | ---: | ---: |
| Zero price | 0¢ | 95% | 1,000 ms |
| Low | 1¢ | 95% | 1,000 ms |
| Medium | 3¢ | 95% | 1,000 ms |
| Exact boundary | 5¢ | 90% | 3,000 ms |
| High | 8¢ | 95% | 1,000 ms |
| Low quality | 2¢ | 89% | 1,000 ms |
| Slow | 2¢ | 95% | 3,001 ms |

Each price cap uses the same 343 pools. For missing-data tests we replace every combination of one, two or three positions with an unknown option carrying zero samples. The positive-price control enumerates the six remaining profiles separately. Frequencies reflect the grid design. They cannot estimate production traffic or actual refusal rates.

From the repository root, use a Python 3.12 environment with the cited Sandcastle checkout installed. Charts require Pillow and Helvetica Neue or DejaVu Sans.

```sh
PYTHONPATH=. python study/measure.py
python -m pip install Pillow
python study/charts.py
```

Before enabling enforcement, replay representative historical snapshots with tenant-specific policies and compare completion rates, actual spend, downstream quality and added latency. The current evidence supports an opt-in comparison trial.

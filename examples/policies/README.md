# Verified Policy Compiler · pilot

Write a rule in a supported Czech or English form, review the normalized numbers and compare decisions locally. The compiler runs offline without an LLM. Two example policies have passed standalone AnTT checks. The generated Rattle targets are still awaiting verification.

## One monthly decision

> Each agent may spend at most 500 EUR per month. Sensitive data must stay in the EU. Orders above 100 EUR require human approval.

With €399.99 already committed, an EU destination, sensitive data and no approval, one cent changes the outcome.

| Proposed order | Total | Decision | Reason |
| ---: | ---: | --- | --- |
| €100.00 | €499.99 | ALLOW | The approval rule applies strictly above €100 |
| €100.01 | €500.00 | APPROVAL_REQUIRED | The order reaches the budget and needs permission |
| €100.02 | €500.01 | OVER_BUDGET | Approval cannot override the cap |

Each row starts from the same balance. For simultaneous requests the caller must reserve funds atomically. The compiler evaluates a snapshot. It does not keep a ledger, identify an approver or establish where data actually flows.

[English](spend.en.txt) · [Czech](spend.cs.txt) · [Review JSON](spend/policy.json) · [AnTT theorem](spend/spec/src/Lib.antt) · [Rattle function](spend/rattle/src/lib.rt)

## One routing decision

> Cost per request at most 0.05 USD. Quality at least 90%. Latency at most 3000 ms.

A model costing $0.06 passes a $0.20 workflow cap but fails this policy. The observer retains Sandcastle's original decision and reports the stricter result separately. It applies the smaller cost and latency limits and the higher quality threshold. The generated predicate takes permission and the current best price as inputs. Equal prices preserve the first winner.

[English](route.en.txt) · [Czech](route.cs.txt) · [Review JSON](route/policy.json) · [AnTT theorem](route/spec/src/Lib.antt) · [Rattle function](route/rattle/src/lib.rt)

## Run from the repository root

Use Python 3.11 or later. Omit `--out` for preview only. Output requires a new directory.

```sh
python -m sandcastle_verified.compiler examples/policies/spend.cs.txt --out my-policy
python -m sandcastle_verified.compiler examples/policies/route.en.txt
```

With the package installed, `sandcastle-policy` is the equivalent command. With Sandcastle installed, run `python -m examples.compiled` for the [offline demo](../compiled.py). To compare another routing rule, assign the compiled numeric policy to `shadow_policy` on an instance using [ShadowMixin](../../sandcastle_verified/shadow.py).

```python
from pathlib import Path
from sandcastle_verified.compiler import compile_policy

rule = compile_policy(Path("examples/policies/spend.en.txt").read_text())
assert (
    rule.decide(
        committed_cents=39999,
        order_cents=10001,
        sensitive=True,
        in_eu=True,
        approved=False,
    )
    == "APPROVAL_REQUIRED"
)
```

### Language boundaries

Use the three clauses of either template. Change numbers and clause order freely. Separate clauses with a period and whitespace or a semicolon. Czech accents and letter case are optional. A comma or dot is a decimal mark. Do not group thousands. EUR amounts allow two decimal places, USD six, percentage points four and seconds three. Milliseconds must be integers. Unknown, incomplete, duplicate, mixed-purpose or unreachable approval rules fail before generation. There is no currency conversion.

### Reproduce the proof check

With a running [rattle-macos](https://github.com/gizmax/rattle-skill/blob/main/MACOS.md) guest and its Stage 0 AnTT binary, run these commands on the Mac.

```sh
scripts/check-policies.sh
scripts/check-spec.sh my-policy
```

The first command regenerates both fixtures, compares the emitted files and runs AnTT without cache. It then changes just the routing predicate to allow 50,001 microdollars while keeping its contract at 50,000. The checker must reject this mutation and report the boundary violation. The second command checks your own generated example.

[Recorded checker output](check.log) from [upstream 3237c149](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56) shows zero holes in each original module and one rejected declaration in the mutated module. AnTT used the native natural-number extension. The proof establishes that the Boolean decision in each AnTT module is equivalent to its stated conditions for all natural-number and Boolean inputs. Review the numbers and interpretation yourself. A shared error in the parser or templates could affect both sides.

To verify executable code separately, copy the generated `rattle/` folder to a new package within the upstream Rattle Bazel module and run `bazel build //PACKAGE:compiled_policy` once the compiler is ready. Python tests and AnTT checks alone do not certify an executable, the translation from human language, concurrent spending or an entire workflow.

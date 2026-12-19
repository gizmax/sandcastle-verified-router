"""Small controlled-language compiler. Every clause must match in full."""

import argparse
import json
import re
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path

from . import MAX, Policy

N = r"([0-9]{1,20}(?:[.,][0-9]+)?)"
RULES = {
    "price": rf"(?:cena za pozadavek nejvyse|cost per request at most) {N} usd",
    "quality": rf"(?:kvalita nejmene|quality at least) {N} ?%",
    "latency": rf"(?:latence nejvyse|latency at most) {N} (ms|s)",
    "budget": rf"(?:zadny agent nesmi utratit vice nez {N} eur mesicne|each agent may spend at most {N} eur per month)",
    "eu": r"(?:citliva data nesmeji opustit eu|sensitive data must stay in the eu)",
    "approval": rf"(?:objednavky nad {N} eur vyzaduji souhlas cloveka|orders above {N} eur require human approval)",
}


def units(raw, digits):
    integer, _, fraction = raw.replace(",", ".").partition(".")
    if len(fraction) > digits:
        raise ValueError(f"Too many decimal places in {raw}")
    return int(integer + fraction.ljust(digits, "0"))


@dataclass(frozen=True)
class Spending:
    monthly_eur_cents: int
    approval_above_eur_cents: int

    def __post_init__(self):
        if any(
            type(x) is not int or not 0 <= x <= MAX
            for x in (self.monthly_eur_cents, self.approval_above_eur_cents)
        ):
            raise ValueError("Invalid cent amount")
        if self.approval_above_eur_cents >= self.monthly_eur_cents:
            raise ValueError(
                "Approval threshold is unreachable within the monthly limit"
            )

    def decide(self, *, committed_cents, order_cents, sensitive, in_eu, approved):
        if any(
            type(x) is not int or not 0 <= x <= MAX
            for x in (committed_cents, order_cents)
        ):
            raise ValueError("Invalid cent amount")
        if any(type(x) is not bool for x in (sensitive, in_eu, approved)):
            raise ValueError("Explicit Boolean declarations required")
        if committed_cents + order_cents > self.monthly_eur_cents:
            return "OVER_BUDGET"
        if sensitive and not in_eu:
            return "REGION_DENIED"
        if order_cents > self.approval_above_eur_cents and not approved:
            return "APPROVAL_REQUIRED"
        return "ALLOW"


def compile_policy(text: str) -> Policy | Spending:
    if not text.strip() or len(text) > 4096:
        raise ValueError("Expected 1 to 4096 characters")
    normalized = "".join(
        c
        for c in unicodedata.normalize("NFD", text.lower())
        if not unicodedata.combining(c)
    )
    normalized = " ".join(normalized.split()).removesuffix(".")
    values = {}
    for clause in re.split(r"\.\s+|;\s*", normalized):
        for key, pattern in RULES.items():
            match = re.fullmatch(pattern, clause)
            if match:
                if key in values:
                    raise ValueError(f"Duplicate or conflicting clause: {key}")
                values[key] = [x for x in match.groups() if x is not None]
                break
        else:
            raise ValueError(f"Unsupported clause: {clause!r}")
    if values.keys() == {"price", "quality", "latency"}:
        duration, scale = values["latency"]
        return Policy(
            units(values["price"][0], 6),
            units(values["quality"][0], 4),
            units(duration, 3 if scale == "s" else 0),
        )
    if values.keys() == {"budget", "eu", "approval"}:
        return Spending(units(values["budget"][0], 2), units(values["approval"][0], 2))
    raise ValueError(
        "Use exactly one complete policy: price, quality, latency OR budget, EU, approval"
    )


def emit(policy):
    """Emit the same numeric bounds in separate logical and executable representations."""
    if isinstance(policy, Spending):
        b, a = policy.monthly_eur_cents, policy.approval_above_eur_cents
        kind = "monthly_spend"
        inputs = "committed amount"
        flags = "sensitive local approved"
        condition = f"(leb (committed + amount) {b}) && ((not sensitive) || local) && ((leb amount {a}) || approved)"
        claim = f"(committed + amount ≤ {b}) × ((sensitive ≡ true) → local ≡ true) × (({a} < amount) → approved ≡ true)"
        body = f"""    if committed > {b} {{ return false; }}
    if amount > {b} - committed {{ return false; }}
    if sensitive && !local {{ return false; }}
    amount <= {a} || approved"""
        details = {
            "scope": "one agent and month, including outstanding reservations",
            "sensitive_region": "EU",
            **asdict(policy),
        }
    else:
        if policy.regions is not None or policy.sensitive or policy.blocked:
            raise ValueError("Only numeric routing clauses are supported")
        c, q, t = policy.max_cost_micros, policy.min_quality_ppm, policy.max_latency_ms
        kind = "candidate"
        inputs = "cost quality latency best"
        flags = "allowed"
        condition = f"allowed && (leb cost {c}) && (leb {q} quality) && (leb latency {t}) && (ltb cost best)"
        claim = f"(allowed ≡ true) × (cost ≤ {c}) × ({q} ≤ quality) × (latency ≤ {t}) × (cost < best)"
        body = f"""    if !allowed {{ return false; }}
    if cost > {c} {{ return false; }}
    if quality < {q} {{ return false; }}
    if latency > {t} {{ return false; }}
    cost < best"""
        details = {
            "max_cost_micros": c,
            "min_quality_ppm": q,
            "max_latency_ms": t,
            "currency": "USD",
            "ties": "first",
        }
    names = inputs + " " + flags
    signature = ", ".join(
        [f"{x}: u64" for x in inputs.split()] + [f"{x}: bool" for x in flags.split()]
    )
    rt = f"""#![targets("x86_64-linux")]

#[total]
pub fn accept({signature}) -> bool
    ensures {{ (result ≡ true) ↔ ({claim}) }}
{{
{body}
}}
"""
    antt = f"""from Prim.Native.Nat use ℕ, ◌+◌, ◌<◌, ◌≤◌
from native.Bool use leb, ltb
from std.Bool use Bool, true, not, ◌&&◌, ◌||◌
from std.Logic use ◌↔◌
from std.Path use ◌≡◌

abbrev pub accept : {"ℕ → " * len(inputs.split())}{"Bool → " * len(flags.split())}Bool
accept {names} = {condition}

pub correct : ({inputs} : ℕ) ({flags} : Bool) →
    (accept {names} ≡ true) ↔ ({claim})
correct {names} = grind_qf
"""
    if isinstance(policy, Spending):
        antt = antt.replace("use leb, ltb", "use leb")
    else:
        antt = antt.replace("◌+◌, ", "").replace("true, not, ◌&&◌, ◌||◌", "true, ◌&&◌")
    return {
        "policy.json": json.dumps({"kind": kind, **details}, indent=2, sort_keys=True)
        + "\n",
        "spec/src/Lib.antt": antt,
        "spec/antt-project.json": json.dumps(
            {
                "name": "policycheck",
                "mounts": {
                    "std": "/opt/rattle-src/antt/lib",
                    "native": "/opt/rattle-src/antt/lib/native",
                },
                "native-extensions": ["nat"],
            }
        )
        + "\n",
        "rattle/src/lib.rt": rt,
        "rattle/proofs/Lib.antt": "pub from Rattle.core.specs.Lemmas.Auto use auto as default_tactic\n",
        "rattle/BUILD.bazel": 'load("//bazel:rules.bzl", "rattle_library")\n\nrattle_library(name = "compiled_policy")\n',
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    try:
        files = emit(compile_policy(args.source.read_text(encoding="utf-8")))
        if args.out:
            args.out.mkdir(parents=True)
            for name, content in files.items():
                target = args.out / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
        print(files["policy.json"], end="")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

"""Exercise the Rust-compatible executable subset while Rattle bootstraps."""

import random
import subprocess
import sys
import tempfile
from pathlib import Path

from sandcastle_verified import Model, Policy, route

root = Path(__file__).resolve().parents[1]
policy = (root / "rattle/policy/src/lib.rt").read_text()
driver = (root / "rattle/router/src/main.rt").read_text()
with tempfile.TemporaryDirectory() as directory:
    src = Path(directory) / "check.rs"
    binary = src.with_suffix("")
    body = "\n".join(
        line
        for line in policy.splitlines()
        if not line.startswith("#") and not line.strip().startswith("ensures ")
    )
    src.write_text(
        "mod policy {\n"
        + body
        + "\n}\n"
        + driver.replace("#![dialect(Rust)]", "").replace(
            "fn main() -> u8", "fn run() -> u8"
        )
        + "\nfn main() { std::process::exit(run() as i32); }\n"
    )
    subprocess.run(["rustc", "--edition=2021", str(src), "-o", str(binary)], check=True)
    command = sys.argv[1:] or [str(binary)]
    rng = random.Random(7)
    for i in range(128):
        rows = [
            Model(
                str(k),
                rng.choice([None, 0, 4, 5, 6]),
                rng.choice([5, 6, 7]),
                rng.choice([0, 3, 4]),
            )
            for k in range(i % 9)
        ]
        route(rows, Policy(5, 6, 3, blocked=frozenset({"2"})), command=command)
    print("128 cross-checks passed", command)

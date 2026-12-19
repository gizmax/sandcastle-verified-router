#!/usr/bin/env bash
# Run in the repository root with the local rattle-macos guest active.
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
for kind in route spend; do
    python3 -m sandcastle_verified.compiler "examples/policies/$kind.cs.txt" --out "$tmp/$kind"
    diff -ru "examples/policies/$kind" "$tmp/$kind"
    scripts/check-spec.sh "$tmp/$kind"
done
python3 - "$tmp/route/spec/src/Lib.antt" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1])
s=p.read_text()
assert s.count("leb cost 50000")==1
p.write_text(s.replace("leb cost 50000","leb cost 50001"))
PY
if scripts/check-spec.sh "$tmp/route" > "$tmp/mutant.log" 2>&1; then
    echo "Unexpected acceptance of a cost limit increased by one microdollar" >&2
    exit 1
fi
cat "$tmp/mutant.log"
grep -F 'NoProofFound' "$tmp/mutant.log"
grep -F '1 rejected' "$tmp/mutant.log"
grep -F '`cost` = `50001`' "$tmp/mutant.log" >/dev/null
echo "Negative control passed"

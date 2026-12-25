"""Ask the public OSV database about known vulnerabilities in the locked packages.

Sends package names and versions only: uv run python scripts/check_dependencies.py
"""

import json
import sys
import tomllib
import urllib.request
from pathlib import Path

lock = tomllib.loads((Path(__file__).parents[1] / "uv.lock").read_text(encoding="utf-8"))
packages = [(p["name"], p["version"]) for p in lock["package"] if "registry" in p.get("source", {})]
query = {
    "queries": [{"package": {"ecosystem": "PyPI", "name": n}, "version": v} for n, v in packages]
}
request = urllib.request.Request(
    "https://api.osv.dev/v1/querybatch",
    json.dumps(query).encode(),
    {"Content-Type": "application/json"},
)
with urllib.request.urlopen(request, timeout=60) as r:
    results = json.load(r)["results"]
found = [
    (p, [v["id"] for v in x["vulns"]])
    for p, x in zip(packages, results, strict=True)
    if x.get("vulns")
]
for (name, version), ids in found:
    print(f"{name} {version}: {', '.join(ids)}")
print(f"{len(packages)} packages checked, {len(found)} with known vulnerabilities")
sys.exit(bool(found))

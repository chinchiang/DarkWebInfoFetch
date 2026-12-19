"""Enforce the Node.js security floor offline, optionally checking upstream."""
import argparse
import json
import re
import subprocess
import urllib.request
from pathlib import Path

MINIMUM = (24, 24, 0)
INDEX = "https://nodejs.org/dist/index.json"


def version(value):
    if not re.fullmatch(r"v\d+\.\d+\.\d+", value):
        raise ValueError(f"Unexpected Node.js version {value!r}")
    return tuple(map(int, value[1:].split(".")))


def check(current, lts, releases=None):
    installed = version(current)
    if not lts or installed[0] != MINIMUM[0] or installed < MINIMUM:
        raise ValueError(f"{current} requires upgrade to Node.js 24 LTS >= v24.24.0")
    if releases is not None:
        latest = max(version(row["version"]) for row in releases
                     if row["lts"] and row["version"].startswith("v24."))
        if installed != latest:
            raise ValueError(f"Expected Node.js v{'.'.join(map(str, latest))}, got {current}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--latest", action="store_true", help="require newest official 24 LTS")
    args = parser.parse_args()
    spec = (Path(__file__).resolve().parents[1] / ".node-version").read_text().strip()
    if spec != f"{MINIMUM[0]}.x":
        raise SystemExit(f"Unexpected .node-version: {spec}")
    try:
        current, lts = json.loads(subprocess.check_output(
            ["node", "-p", "JSON.stringify([process.version, process.release.lts])"]))
        releases = None
        if args.latest:
            with urllib.request.urlopen(INDEX, timeout=20) as response:
                releases = json.load(response)
        check(current, lts, releases)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Node.js check failed: {exc}") from exc
    print(f"Node.js {current} LTS ({lts}) OK" + (" - latest" if args.latest else ""))


if __name__ == "__main__":
    main()

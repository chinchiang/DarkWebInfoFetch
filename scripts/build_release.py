"""Validate then prepare an immutable, explicitly allowlisted public release.

The atomic pointer advances only after all bytes verify. Failed builds retain
the previous release; deploying it is a separate, opt-in workflow operation.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

if __package__:
    from .check_freshness import check as check_freshness
else:
    from check_freshness import check as check_freshness

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_FILES = ("events.html", "data/events.json", "index.html", "archive.html", "metrics.html", "feed.xml",
                "data/feed.json", "data/metrics.jsonl", "data/evaluation-results.json", "data/source-registry.json")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_json(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def verify(path):
    manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
    if {p.relative_to(path).as_posix() for p in path.rglob("*") if p.is_file()} != set(manifest["files"]) | {"manifest.json"}:
        raise ValueError("Release file set differs from manifest")
    for name, expected in manifest["files"].items():
        file = (path / name).resolve()
        if not file.is_relative_to(path.resolve()) or file.is_symlink() or sha(file) != expected:
            raise ValueError(f"Release hash mismatch: {name}")
    return manifest


def build(root=ROOT, output=None, validate=True):
    root = Path(root).resolve()
    output = Path(output or root / "build").resolve()
    if validate:
        subprocess.run([sys.executable, str(root / "scripts" / "validate_data.py")], cwd=root, check=True)
    output.mkdir(parents=True, exist_ok=True)
    releases = output / "releases"
    releases.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output, prefix="candidate-") as temporary:
        stage = Path(temporary)
        for name in PUBLIC_FILES:
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root / name, target)
        assets = stage / "assets"
        assets.mkdir()
        for file in (root / "assets").iterdir():
            if file.is_file() and not file.is_symlink() and file.suffix in {".js", ".css", ".png", ".svg", ".ico", ".webp"} and file.name != "label.js":
                shutil.copyfile(file, assets / file.name)
        # Evaluation source text remains internal; never deploy the repository root.
        (stage / "label.html").write_text('<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>內部標註工作台</title><h1>標註資料僅供內部使用</h1><p>公開發布包不包含人工樣本或永久語料。請在受控的本機工作區開啟標註工作台。</p><a href="index.html">返回情資列表</a></html>', encoding="utf-8")
        feed = json.loads((stage / "data/feed.json").read_text(encoding="utf-8"))
        if not feed.get("parser_version") or not feed.get("posts"):
            raise ValueError("Missing versioned evidence feed")
        freshness_errors = check_freshness(feed)
        if freshness_errors:
            raise ValueError("Release freshness gate: " + "; ".join(freshness_errors))
        held = set(feed.get("publication_holds", []))
        if any(p.get("handle") in held for p in feed["posts"]):
            raise ValueError("Held source in release")
        files = {p.relative_to(stage).as_posix(): sha(p) for p in sorted(stage.rglob("*")) if p.is_file()}
        release_id = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()[:24]
        manifest = {"schema_version": 1, "parser_version": feed["parser_version"], "rules_version": feed["rules_version"],
                    "release_id": release_id, "prepared_at": datetime.now(timezone.utc).isoformat(),
                    "published_at": None, "fetched_at": feed.get("fetched_at"), "files": files}
        atomic_json(stage / "manifest.json", manifest)
        verify(stage)
        target = releases / release_id
        if target.exists():
            verify(target)
        else:
            os.replace(stage, target)
            verify(target)
        pointer = output / "current.json"
        if pointer.exists():
            old = json.loads(pointer.read_text(encoding="utf-8"))
            if old.get("release_id") != release_id:
                atomic_json(output / "previous.json", old)
        atomic_json(pointer, {"schema_version": 1, "release_id": release_id, "manifest_sha256": sha(target / "manifest.json")})
        return target


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    parser.add_argument("--rollback", action="store_true")
    args = parser.parse_args()
    output = (args.output or ROOT / "build").resolve()
    if args.rollback:
        previous = json.loads((output / "previous.json").read_text(encoding="utf-8"))
        target = output / "releases" / previous["release_id"]
        if not target.resolve().is_relative_to((output / "releases").resolve()):
            raise ValueError("Invalid rollback path")
        verify(target)
        if sha(target / "manifest.json") != previous["manifest_sha256"]:
            raise ValueError("Rollback manifest mismatch")
        atomic_json(output / "current.json", previous)
    else:
        target = build(output=output)
    print(target)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
            stream.write(f"path={target.as_posix()}\n")


if __name__ == "__main__":
    main()

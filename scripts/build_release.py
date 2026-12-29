"""Validate then prepare an immutable, explicitly allowlisted public release.

The atomic pointer advances only after all bytes verify. Failed builds retain
the previous release; deploying it is a separate, opt-in workflow operation.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

if __package__:
    from .check_freshness import check as check_freshness
else:
    from check_freshness import check as check_freshness

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_ASSETS = {"app.js", "events.js", "events.css", "reader.js", "metrics.js", "style.css", "favicon.svg", "mascot.png", "mascot.webp"}
# Self-hosted web fonts and the licence texts the OFL requires to travel with them.
PUBLIC_ASSETS |= {"OFL-chakra-petch.txt", "OFL-ibm-plex-mono.txt"}
PUBLIC_ASSETS |= {f"chakra-petch-{subset}-{weight}.woff2" for subset in ("latin", "latin-ext") for weight in (500, 600, 700)}
PUBLIC_ASSETS |= {f"ibm-plex-mono-{subset}-{weight}.woff2" for subset in ("latin", "latin-ext", "cyrillic") for weight in (400, 500, 600)}
PRIVATE_KEYS = {"password", "salt", "csrf", "owner", "notes", "private_notes", "watch_id", "reviewer", "recipient", "webhook_url", "session_token"}
PUBLIC_FILES = ("privacy.html", "events.html", "data/events.json", "index.html", "archive.html", "metrics.html", "feed.xml",
                "data/feed.json", "data/metrics.jsonl", "data/evaluation-results.json", "data/source-registry.json")
# Written back by the deploy job after the first successful publish, so a
# checkout that has never deployed does not have it and must still build.
OPTIONAL_PUBLIC_FILES = ("data/publication.json",)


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


def scan_public(stage, strict=True):
    def scan(value, path):
        if isinstance(value, dict):
            if PRIVATE_KEYS.intersection(value):
                raise ValueError("Private collaboration fields in public artifact: " + path)
            for nested in value.values():
                scan(nested, path)
        elif isinstance(value, list):
            for nested in value:
                scan(nested, path)
    for file in stage.rglob("*"):
        if not file.is_file():
            continue
        name = file.relative_to(stage).as_posix()
        permitted = name in PUBLIC_FILES or name in OPTIONAL_PUBLIC_FILES or name in {"label.html", "manifest.json"} or name.startswith("assets/") and file.name in PUBLIC_ASSETS or re.fullmatch(r"data/reader/(?:index\.json|latest\.xml|detail-[a-f0-9]{24}\.json)", name)
        if not permitted:
            raise ValueError("Unapproved public artifact: " + name)
        if file.suffix in {".json", ".jsonl"}:
            try:
                values = [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines() if line.strip()] if file.suffix == ".jsonl" else [json.loads(file.read_text(encoding="utf-8"))]
            except ValueError:
                if strict:
                    raise
                continue
            for value in values:
                scan(value, name)
        elif file.suffix == ".xml":
            # RSS is generated from the same records, so a private field that
            # leaked into one would surface here as an element.
            try:
                root = ET.fromstring(file.read_bytes())
            except ET.ParseError:
                if strict:
                    raise
                continue
            tags = {element.tag.rsplit("}", 1)[-1] for element in root.iter()}
            if PRIVATE_KEYS.intersection(tags):
                raise ValueError("Private collaboration fields in public artifact: " + name)


def build(root=ROOT, output=None, validate=True, freshness=True):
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
            # copyfile follows links, so a symlinked data/feed.json would ship
            # whatever private file it points at under an allowlisted name.
            if (root / name).is_symlink():
                raise ValueError(f"Public file cannot be a symlink: {name}")
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root / name, target)
        for name in OPTIONAL_PUBLIC_FILES:
            if (root / name).is_file() and not (root / name).is_symlink():
                target = stage / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(root / name, target)
        reader = root / "data/reader/index.json"
        if reader.exists():
            metadata = json.loads(reader.read_text(encoding="utf-8"))
            for name in ["index.json", *metadata["files"]]:
                if name != "index.json" and name != "latest.xml" and not re.fullmatch(r"detail-[a-f0-9]{24}\.json", name):
                    raise ValueError("Invalid reader artifact name")
                source = reader.parent / name
                if source.is_symlink():
                    raise ValueError("Reader artifact cannot be a symlink")
                target = stage / "data/reader" / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
        elif validate:
            raise ValueError("Missing reader artifacts")
        assets = stage / "assets"
        assets.mkdir()
        for file in (root / "assets").iterdir():
            if file.is_file() and not file.is_symlink() and file.name in PUBLIC_ASSETS:
                shutil.copyfile(file, assets / file.name)
        # Evaluation source text remains internal; never deploy the repository root.
        (stage / "label.html").write_text('<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; base-uri \'none\'; form-action \'none\'"><meta name="viewport" content="width=device-width"><title>內部標註工作台</title><h1>標註資料僅供內部使用</h1><p>公開發布包不包含人工樣本或永久語料。請在受控的本機工作區開啟標註工作台。</p><p>Labelling stays in a local checkout: <code>git pull</code>, then <code>python -m http.server 8765 --bind 127.0.0.1</code> and open <code>http://127.0.0.1:8765/label.html</code>.</p><a href="index.html">返回情資列表</a></html>', encoding="utf-8")
        feed = json.loads((stage / "data/feed.json").read_text(encoding="utf-8"))
        if not feed.get("parser_version") or not feed.get("posts"):
            raise ValueError("Missing versioned evidence feed")
        # validate.yml grades the code, not the data: a stale feed there only means
        # fetch.yml has not finished, and publish.yml plus watchdog.yml still gate it.
        freshness_errors = check_freshness(feed) if freshness else []
        if freshness_errors:
            raise ValueError("Release freshness gate: " + "; ".join(freshness_errors))
        held = set(feed.get("publication_holds", []))
        if any(p.get("handle") in held for p in feed["posts"]):
            raise ValueError("Held source in release")
        retired = set(feed.get("retired", []))
        if any(p.get("handle") in retired for p in feed["posts"]):
            raise ValueError("Retired source in release")
        scan_public(stage, strict=validate)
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
    parser.add_argument("--skip-freshness", action="store_true",
                        help="build without the data freshness gate; for code-only checks, never for publishing")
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
        target = build(output=output, freshness=not args.skip_freshness)
    print(target)
    if os.environ.get("GITHUB_OUTPUT"):
        # The deploy job records what went live from these, since the artifact
        # itself is built before anyone knows whether the deploy succeeds.
        manifest = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
            stream.write(f"path={target.as_posix()}\n")
            stream.write(f"release_id={manifest['release_id']}\n")
            stream.write(f"fetched_at={manifest.get('fetched_at') or ''}\n")


if __name__ == "__main__":
    main()

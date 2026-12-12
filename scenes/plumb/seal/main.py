import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import time
import tomllib
from pathlib import Path

import reader
import stamp


def digest(data):
    return hashlib.sha256(data).hexdigest()


def revision(source, environment):
    def git(*args):
        return subprocess.check_output(
            ["git", *args], cwd=source, env=environment, stderr=subprocess.PIPE, text=True
        ).strip()

    if git("status", "--porcelain", "--untracked-files=all"):
        raise ValueError("input repository must be clean")
    return git("rev-parse", "HEAD"), git("rev-parse", "HEAD^{tree}")


def specimen(source, environment):
    commit, tree = revision(source, environment)
    if any((source / name).is_symlink() for name in ("plumb.toml", "simplex.toml")):
        raise ValueError("workspace manifests must be regular files")
    policy = tomllib.loads((source / "plumb.toml").read_text())
    release = policy["release"]
    seat, = release["simplex"]["lemmas"]
    if not re.fullmatch("[a-z][a-z0-9_-]*", seat):
        raise ValueError("expected one simple Lemma seat")
    base = source / "lemmas" / seat
    if any(path.is_symlink() for path in (source / "lemmas", base, *base.rglob("*"))):
        raise ValueError("the fixture cannot contain symbolic links")
    package = tomllib.loads((base / "simplex.toml").read_text())
    lemma = package["lemma"]
    version = lemma["version"]
    if package.get("dependencies") or lemma["channel"] != "stable":
        raise ValueError("expected a dependency-free stable coordinate")
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("invalid version")
    if lemma["scope"] != "perish" or lemma["name"] != seat:
        raise ValueError("expected a perish Lemma matching its seat")
    return dict(commit=commit, tree=tree, seat=seat, marker="v" + version,
                coordinate=f"perish/{seat}/{version}/stable", specs={key: release.get("specs", {}).get(key) for key in ("version", "source")})


def execute(record, stage, action):
    entry = record["stages"][stage]
    entry["state"] = "failed"
    start = time.monotonic()
    try:
        result = action()
        entry.update(result)
        if result.get("ok") is False:
            raise ValueError(result.get("detail") or "command failed")
        entry["state"] = "passed"
        return result
    except Exception:
        record["failed"] = stage
        raise
    finally:
        entry["seconds"] = round(time.monotonic() - start, 3)


def produce(source, simplex, env, seat):
    result = subprocess.run([simplex, "seal", f"lemmas/{seat}"], cwd=source, env=env,
                            capture_output=True, timeout=90)
    return dict(ok=result.returncode == 0 and bool(result.stdout), code=result.returncode,
                bytes=len(result.stdout), sha256=digest(result.stdout),
                detail=result.stderr.decode(errors="replace").strip()[:300] or (f"seal exit {result.returncode}" if result.returncode else ""))


def assemble(work, tools, item, expected):
    source = work / "workspace"
    source.mkdir()
    stamp.prepare(tools.source, source, item)
    home = work / "simplex"
    cmd = [tools.simplex, "publish", "lemmas/" + item["seat"], "--home", home]
    result = subprocess.run(cmd, cwd=source, env=reader.environment(work),
                            capture_output=True, timeout=90)
    if result.returncode:
        error = result.stderr.decode(errors="replace").strip()[:300]
        return dict(ok=False, code=result.returncode, detail=error or "local Simplex publish failed")
    directory = home / "store" / item["coordinate"]
    archive = directory / "source.tar"
    seal = directory / "seal.toml"
    if any(path.is_symlink() or not path.is_file() for path in (archive, seal)):
        raise ValueError("local Simplex publish did not create a regular archive and seal")
    observed = digest(seal.read_bytes())
    match = observed == expected
    return dict(ok=match, code=0, sha256=observed, bytes=seal.stat().st_size,
                source=digest(archive.read_bytes()), archive_bytes=archive.stat().st_size,
                detail="" if match else "local Simplex publish produced a different seal")


def compare(work, tools, item, expected):
    result = stamp.run(work, tools.source, tools, item)
    if result["ok"] and result["sha256"] != expected:
        result.update(ok=False, detail="stamp regenerated different seal bytes")
    if result["ok"]:
        result["detail"] = "isolated dry-run, no tags"
    return result


def identify(record, work, tools):
    env = reader.environment(work)
    for name, binary in (("simplex", tools.simplex), ("plumb", tools.plumb)):
        record[name] = dict(sha256=digest(binary.read_bytes()), version=subprocess.check_output(
            [binary, "--version"], env=env, stderr=subprocess.PIPE, text=True, timeout=10).strip())
    record["wharf"] = dict(sha256=digest(tools.archive.read_bytes()),
                           commit=reader.unpack(tools.archive, work / "wharf"))
    return specimen(tools.source, env)


def trial(record, work, tools):
    env = reader.environment(work)
    item = execute(record, "input", lambda: identify(record, work, tools))
    sealed = execute(record, "produce", lambda: produce(tools.source, tools.simplex, env, item["seat"]))
    expected = sealed["sha256"]
    execute(record, "stamp", lambda: compare(work, tools, item, expected))
    parcel = execute(record, "package", lambda: assemble(work, tools, item, expected))
    execute(record, "wharf", lambda: reader.check(work, item, parcel))
    if revision(tools.source, env) != (item["commit"], item["tree"]):
        raise ValueError("input changed during the comparison")


def main(tools):
    steps = ["input", "produce", "stamp", "package", "wharf"]
    record = dict(lane=tools.lane, stages={key: dict(state="not-run") for key in steps},
                  failed=None, cleanup=False)
    start = time.monotonic()
    directory = None
    paths = [tools.source, tools.archive, tools.simplex, tools.plumb, tools.root]
    try:
        if not all(item.is_absolute() for item in paths):
            raise ValueError("set SEAL_SOURCE and SEAL_WHARF to absolute paths, see run.sh --help")
        with tempfile.TemporaryDirectory(dir=tools.root) as directory:
            trial(record, Path(directory), tools)
    except Exception as error:
        record["failed"] = record["failed"] or "setup-or-integrity"
        record["error"] = str(error)[:360]
    finally:
        record["cleanup"] = directory is None or not Path(directory).exists()
        record["seconds"] = round(time.monotonic() - start, 3)
        line = json.dumps(record, sort_keys=True)
        for private in [directory, *paths]:
            if private and len(str(private)) > 1:
                line = line.replace(json.dumps(str(private))[1:-1], "<local>")
        print(line, flush=True)
    return int(bool(record["failed"]) or not record["cleanup"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("lane")
    for key in ["simplex", "plumb", "source", "archive"]:
        parser.add_argument(key, type=Path)
    sys.exit(main(parser.parse_args()))

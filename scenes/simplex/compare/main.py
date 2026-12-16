import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
import tomllib
from pathlib import Path

import fetch
import judge
import trial


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def host():
    system = platform.system().lower()
    machine = platform.machine().lower()
    arch = "arm64" if machine in ("aarch64", "arm64") else machine
    return f"{system}-{arch}"


def matrix(raw, current):
    items = [entry.strip() for entry in raw.split(",") if entry.strip()]
    if not items:
        items = ["linux-x86_64", "darwin-arm64", "windows-x86_64"]
    result = {}
    for item in items:
        if item == current:
            result[item] = {"status": "not-run", "reason": "pending setup and compiler validation"}
        else:
            result[item] = {
                "status": "not-run",
                "reason": f"host platform is {current}; cannot execute {item} native binary",
            }
    return result


def seeds(scene):
    reason = "pending setup and compiler validation"
    coordinates = {"enigma": "perish/enigma/0.2.0/stable", "keel": "perish/keel/0.34.0/stable"}
    paths = ["evolve/codec/format.sx", "gate/recover.sx"]
    try:
        pins = tomllib.loads((scene / "parcels.toml").read_text())
        for name in ("enigma", "keel"):
            coordinates[name] = f"perish/{name}/{pins[name]['version']}/stable"
    except (OSError, ValueError, KeyError):
        pass
    try:
        config = tomllib.loads((scene / "compare" / "baseline.toml").read_text())
        paths = [entry["path"] for entry in config["specs"]]
    except (OSError, ValueError, KeyError):
        pass
    return {
        "enigma": judge.skeleton("small", coordinates["enigma"], [], reason),
        "keel": judge.skeleton("large", coordinates["keel"], paths, reason),
    }


def identify(binary, origin, current, path):
    if not binary:
        raise ValueError("SIMPLEX_CANDIDATE is required; see scenes/simplex/compare/run.sh --help")
    target = Path(binary)
    if not target.is_absolute():
        raise ValueError("SIMPLEX_CANDIDATE must be an absolute path")
    if not target.is_file() or not os.access(target, os.X_OK):
        raise ValueError("compiler binary is missing or not executable")
    result = subprocess.run(
        [str(target), "--version"],
        env={"PATH": path, "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"},
        capture_output=True,
        text=True,
        timeout=15,
    )
    if result.returncode != 0 or not result.stdout.strip():
        raise ValueError(f"compiler --version failed with exit {result.returncode}")
    return target, {
        "version": result.stdout.strip(),
        "sha256": digest(target),
        "platform": current,
        "origin": origin,
    }


def refresh(record, name, start):
    entry = record["specimens"][name]
    stages = entry["stages"]
    diffs = []
    for key in ("seal_capacity", "seal_read_build", "runtime_behavior"):
        diffs.extend(stages[key].get("differences", []))
    entry["differences"] = diffs
    entry["seconds"] = round(time.monotonic() - start, 3)
    record["timings"][f"{name}_seconds"] = entry["seconds"]
    combined = []
    for key in ("enigma", "keel"):
        combined.extend(record["specimens"][key].get("differences", []))
    record["differences"] = combined


def evaluate(specimen, baseline, config, record):
    start = time.monotonic()
    name = specimen["name"]
    entry = record["specimens"][name]
    entry["coordinate"] = specimen["coordinate"]
    entry["status"] = "running"
    entry["reason"] = ""
    first = trial.seal(config["formal"], specimen, config["work"], config["path"])
    second = trial.seal(config["candidate"], specimen, config["work"], config["path"])
    sealed = judge.capacity(name, first, second, config["evolution"])
    entry["stages"]["seal_capacity"] = sealed
    refresh(record, name, start)
    built1, ran1 = trial.consumer(config["formal"], specimen, config)
    built2, ran2 = trial.consumer(config["candidate"], specimen, config)
    built = judge.build(name, built1, built2)
    entry["stages"]["seal_read_build"] = built
    checked = judge.probe(name, ran1, ran2)
    behavior = entry["stages"]["runtime_behavior"]
    behavior["probe"] = checked
    behavior["differences"] = list(checked["differences"])
    behavior["seconds"] = checked["seconds"]
    refresh(record, name, start)
    extra = {}
    if baseline is not None:
        left = trial.specs(config["formal"], specimen, baseline, config)
        right = trial.specs(config["candidate"], specimen, baseline, config)
        for item in baseline["paths"]:
            extra[item] = {"formal": left[item], "candidate": right[item]}
    behavior = judge.runtime(name, ran1, ran2, extra)
    entry["stages"]["runtime_behavior"] = behavior
    refresh(record, name, start)
    ok = sealed["compatible"] and built["compatible"] and behavior["compatible"]
    entry["compatible"] = ok
    entry["status"] = "passed" if ok else "failed"
    return ok


def execute(args, record, folder):
    current = record["host_platform"]
    formal, left = identify(args.formal, "seatrial:SEATRIAL_BINARY_SIMPLEX", current, args.path)
    record["compilers"]["formal"] = left
    candidate, right = identify(args.candidate, args.origin or "env:SIMPLEX_CANDIDATE", current, args.path)
    record["compilers"]["candidate"] = right
    root = Path(folder)
    env = {"PATH": args.path, "HOME": str(root), "TMPDIR": str(root), "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"}
    started = time.monotonic()
    parcels, baseline = fetch.load(args.scene, root, env)
    record["timings"]["fetch_seconds"] = round(time.monotonic() - started, 3)
    record["inputs"] = {
        "parcels": {name: item["info"] for name, item in parcels.items()},
        "baseline": baseline["info"],
    }
    config = {
        "work": root,
        "scene": args.scene,
        "formal": formal,
        "candidate": candidate,
        "path": args.path,
        "evolution": args.evolution.strip(),
    }
    if current in record["targets"]:
        record["targets"][current] = {"status": "executed", "reason": ""}
    small = evaluate(parcels["enigma"], None, config, record)
    large = evaluate(parcels["keel"], baseline, config, record)
    record["compatible"] = small and large


def scrub(line, secrets):
    for item in secrets:
        text = str(item)
        if text and len(text) > 1:
            line = line.replace(json.dumps(text)[1:-1], "<local>")
    return line


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--lane", required=True)
    parser.add_argument("--scene", type=Path, required=True)
    parser.add_argument("--formal", required=True)
    parser.add_argument("--candidate", default="")
    parser.add_argument("--origin", default="")
    parser.add_argument("--targets", default="")
    parser.add_argument("--evolution", default="")
    parser.add_argument("--path", default=os.defpath)
    args = parser.parse_args()
    current = host()
    record = {
        "case": "simplex-compare",
        "lane": args.lane,
        "host_platform": current,
        "targets": matrix(args.targets, current),
        "seal_evolution": args.evolution.strip(),
        "qualification_scope": (
            "rapid read-only diagnostic comparison (default=false); covers small (enigma) and large (keel) "
            "seal capacity, large-seal consumer build, and deterministic runtime behavior without requiring "
            "identical native machine code; does not replace full Keel 146 unit specs, default scenes/simplex "
            "four-domain sea trials (#165/#168), or cross-platform qualification; --scenes is local development only"
        ),
        "compilers": {},
        "inputs": {},
        "specimens": seeds(args.scene),
        "differences": [],
        "timings": {"total_seconds": 0.0, "fetch_seconds": 0.0, "enigma_seconds": 0.0, "keel_seconds": 0.0},
        "compatible": False,
        "cleanup": False,
        "error": "",
    }
    start = time.monotonic()
    folder = None
    try:
        args.work.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=args.work) as folder:
            execute(args, record, folder)
    except Exception as error:
        reason = str(error)[:360]
        record["error"] = reason
        record["compatible"] = False
        if current in record["targets"] and record["targets"][current].get("status") == "not-run":
            record["targets"][current]["reason"] = f"aborted before execution: {reason}"
        judge.unfinished(record["specimens"], f"skipped because execution aborted: {reason}")
    finally:
        record["cleanup"] = folder is None or not Path(folder).exists()
        record["timings"]["total_seconds"] = round(time.monotonic() - start, 3)
        line = scrub(json.dumps(record, sort_keys=True), [folder, args.work, args.scene, args.formal, args.candidate])
        print(line, flush=True)
    return 0 if record["compatible"] and record["cleanup"] and not record["error"] else 1


if __name__ == "__main__":
    sys.exit(main())

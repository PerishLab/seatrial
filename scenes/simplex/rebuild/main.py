import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from rebuild import bounds
from run import Evidence, Store, confine, coordinate, digest


def prepare(scene, work, store, report):
    dependencies = []
    for name in ("wenzi", "wangluo"):
        request = coordinate(name, store.pins[name])
        store.stage(request)
        fields = ", ".join(f'{key} = "{value}"' for key, value in request.items())
        dependencies.append(f"{name} = {{ {fields} }}\n")
    key = f'perish/wangluo/{store.pins["wangluo"]["version"]}/stable'
    seal = store.home / "store" / key / "seal.toml"
    report["seal_bytes"] = seal.stat().st_size
    if report["seal_bytes"] <= 65536:
        raise ValueError(f"{key} seal must exceed 64 KiB")
    homes = [store.home, work / "second-simplex-home"]
    shutil.copytree(store.home / "store", homes[1] / "store")
    spaces = [work / "first", work / "second"]
    for space in spaces:
        app = space / "apps" / "probe"
        app.mkdir(parents=True)
        (space / "simplex.toml").write_text('schema = "simplex.workspace/v1"\napps = ["probe"]\n')
        (app / "simplex.toml").write_text(
            'schema = "simplex.lemma/v1"\n[lemma]\nscope = "seatrial"\nname = "probe"\n'
            'version = "0.1.0"\nchannel = "stable"\n[dependencies]\n' + "".join(dependencies)
        )
        shutil.copyfile(scene / "rebuild" / "main.sx", app / "main.sx")
    return spaces, homes


def rebuild(compiler, layout, evidence, report):
    spaces, homes = layout
    baseline = None
    for directory, cache, expected in [(0, 0, 0), (1, 1, 0), (1, 0, 1), (0, 1, 1)]:
        space, home = spaces[directory], homes[cache]
        label = f"{space.name}/{home.name}"

        def compare(field, wanted, actual, **detail):
            if actual != wanted:
                report["differences"].append(dict(build=label, field=field, expected=wanted, actual=actual, **detail))

        build = dict(workspace=space.name, home=home.name, expected_hit=expected)
        report["builds"].append(build)
        evidence.save(stage="build")
        probe = space / "probe"
        probe.unlink(missing_ok=True)
        env = dict(confine(home), PWD=str(space), SIMPLEX_JOBS="2")
        result = subprocess.run(
            [compiler, "build", "apps/probe/main.sx", "-o", "probe", "--home", home],
            cwd=space, env=dict(env, SIMPLEX_TIMINGS="1"), capture_output=True, timeout=60,
        )
        build["build_exit"] = result.returncode
        result.check_returncode()
        events = [line.split() for line in result.stderr.decode().splitlines()
                  if line.startswith("simplex.time/v1 ")]
        timings = [(name, int(value)) for _, name, start, end, value in events
                   if 0 <= int(start) <= int(end)]
        hits = [value for name, value in timings if name == "slot.hit"]
        compiled = any(name == "compile" for name, _ in timings)
        build.update(hits=hits, compiled=compiled)
        compare("timing events", len(events), len(timings))
        compare("slot.hit", True, bool(hits) and all(hit == expected for hit in hits), values=hits)
        compare("compile", not expected, compiled)
        data = probe.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        build.update(probe_sha256=sha, probe_bytes=len(data))
        compare("ELF", True, data.startswith(b"\x7fELF"))
        embedded = [path.name for path in homes if os.fsencode(path) in data]
        build["embedded_homes"] = embedded
        compare("embedded_homes", [], embedded)
        if baseline is None:
            baseline = data
        elif data != baseline:
            limit = min(len(data), len(baseline))
            offset = next((i for i in range(limit) if data[i] != baseline[i]), limit)
            report["differences"].append(dict(build=label, field="probe_sha256", first_different_byte=offset,
                                              expected=report["builds"][0]["probe_sha256"], actual=sha))
        evidence.save(stage="run", probe_sha256=sha)
        build["exits"] = {}
        for argument, status in (("ok", 0), ("no", 1)):
            run = subprocess.run([probe, argument], cwd=space, env=env, capture_output=True, timeout=5)
            build["exits"][argument] = run.returncode
            compare("exit", status, run.returncode, argument=argument)


def shadow(compiler, work, store, report):
    space = work / "local-import"
    home = space / "home"
    key = Path("cache/perish/wenzi") / store.pins["wenzi"]["version"] / "stable"
    cache = shutil.copytree(store.home / key, home / key)
    aliases = [p for p in cache.iterdir() if re.fullmatch(r"a[0-9a-f]{32}", p.name) and (p / "hex.sx").is_file()]
    if len(aliases) != 1:
        raise ValueError(f"expected one wenzi cache directory with hex.sx, got {aliases}")
    entry, local = aliases[0] / "main.sx", aliases[0] / "hex.sx"
    entry.write_text("import hex\n\npub fn main() -> i64 { hex.amount(16) }\n")
    local.write_text("pub fn amount(value: i64) -> i64 { value + 1 }\n")
    result = report["local_import"] = dict(local_sha256=digest(local), parent_sha256=digest(cache / "hex.sx"))
    if result["local_sha256"] == result["parent_sha256"]:
        raise ValueError("local hex.sx must differ from the parent module")
    env = dict(confine(home), PWD=str(space), SIMPLEX_JOBS="2")
    probe = space / "probe"
    bounds.build([compiler, "build", entry, "-o", probe, "--home", home], space, env)
    data = probe.read_bytes()
    if not data.startswith(b"\x7fELF"):
        raise ValueError("local import probe is not ELF")
    status = subprocess.run([probe], cwd=space, env=env, capture_output=True, timeout=5).returncode
    paths = {path.name: os.fsencode(path) in data for path in (entry, local)}
    result.update(build_exit=0, probe_exit=status, probe_sha256=digest(probe), paths=paths)
    if status != 17:
        report["differences"].append(dict(build="local-import", field="exit", expected=17, actual=status))
    if not all(paths.values()):
        report["differences"].append(dict(build="local-import", field="paths", expected="full local paths", actual=paths))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("work", type=Path)
    parser.add_argument("lane")
    parser.add_argument("scene", type=Path)
    parser.add_argument("compiler", type=Path)
    parser.add_argument("case", choices=["simplex-rebuild"])
    parser.add_argument("evidence")
    args = parser.parse_args()
    work = args.work.resolve() / args.case
    scene, compiler = args.scene.resolve(), args.compiler.resolve()
    report = dict(case=args.case, lane=args.lane, builds=[], differences=[], passed=False,
                  qualification_scope="Linux x86_64 diagnostic for the resolved compiler and pinned parcels only")
    evidence = Evidence(args.evidence)
    try:
        work.mkdir()
        sha = digest(compiler)
        evidence.save(tool_sha256=sha)
        version = subprocess.check_output([compiler, "--version"], text=True, timeout=10).strip()
        report["compiler"] = dict(version=version, sha256=sha)
        evidence.save(stage="fetch")
        store = Store(scene, work, evidence)
        report["parcels"] = store.parcels
        layout = prepare(scene, work, store, report)
        rebuild(compiler, layout, evidence, report)
        evidence.save(stage="bounds")
        folder = work / "bounds"
        folder.mkdir()
        report["bounds"] = bounds.check(compiler, folder)
        evidence.save(stage="local-import")
        shadow(compiler, work, store, report)
        if not report["differences"]:
            evidence.save(stage="complete")
            report["passed"] = True
    except Exception as error:
        failure = dict(stage=evidence.data["stage"], error=type(error).__name__, detail=str(error)[:1500])
        if isinstance(error, subprocess.CalledProcessError):
            evidence.save(child_exit=error.returncode)
            stderr = error.stderr or b""
            failure["stderr"] = (stderr.decode(errors="replace") if isinstance(stderr, bytes) else stderr)[-1500:]
        report["differences"].append(failure)
    print(json.dumps(report, sort_keys=True))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())

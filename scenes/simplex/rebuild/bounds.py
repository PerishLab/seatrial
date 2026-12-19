import hashlib
import os
import subprocess
from pathlib import Path


LIMIT = 1 << 20
CACHE = Path("cache/perish/name/0.2.0/stable/a0123456789abcdef0123456789abcdef")
ENTRY = Path("apps/probe/main.sx")
SOURCE = b"""pub fn main() -> i64 {
    Host.count().as<i64>() + 6
}
"""
MANIFEST = b'schema = "simplex.workspace/v1"\napps = ["probe"]\n'
APP = b"""schema = "simplex.lemma/v1"

[lemma]
scope = "local"
name = "probe"
version = "0.0.0"
channel = "stable"
"""


def workspace(root):
    entry = root / ENTRY
    entry.parent.mkdir(parents=True)
    entry.write_bytes(SOURCE)
    (root / "simplex.toml").write_bytes(MANIFEST)
    return entry


def environment(home, cwd):
    home.mkdir()
    return dict(HOME=str(home), PWD=str(cwd), TMPDIR=str(home),
                SIMPLEX_HOME=str(home / "simplex"), SIMPLEX_JOBS="2", SIMPLEX_TIMINGS="1")


def build(command, cwd, env):
    result = subprocess.run(command, cwd=cwd, env=env, capture_output=True, timeout=60)
    if result.returncode:
        raise ValueError(f"{command} exited {result.returncode}: {result.stderr[-1500:]!r}")
    return result.stderr.decode()


def inspect(binary, source, cwd, env):
    data = binary.read_bytes()
    fields = [part for part in data.split(b"\0") if part.endswith(b".sx/")]
    expected = b"/" + os.fsencode(source).lstrip(b"/") + b"/"
    if not data.startswith(b"\x7fELF") or fields != [expected]:
        raise ValueError(f"{binary}: expected ELF with {expected!r}, found {fields!r}")
    status = subprocess.run([binary], cwd=cwd, env=env, capture_output=True, timeout=10).returncode
    if status != 7:
        raise ValueError(f"{binary}: expected exit 7, got {status}")
    return dict(path=os.fsdecode(fields[0]), probe_exit=status, probe_sha256=hashlib.sha256(data).hexdigest())


def paths(compiler, work):
    project = work / "project"
    shaped = project / CACHE
    root = shaped / "work"
    entry = workspace(root)
    sample = shaped / "sample.sx"
    near = shaped.with_name(shaped.name[:-1]) / "sample.sx"
    near.parent.mkdir()
    sample.write_bytes(SOURCE)
    near.write_bytes(SOURCE)
    results = {}

    def exercise(case, cwd, arg, source):
        env = environment(work / (case + "-home"), cwd)
        command = [compiler, "build"]
        binary = cwd / "probe"
        if arg is not None:
            command.append(arg)
            if source is not None:
                binary = work / case
                command.extend(["-o", binary])
        build(command, cwd, env)
        if source is None:
            files = {p for p in project.rglob("*") if p.is_file()}
            if files != {entry, root / "simplex.toml", sample, near} or binary.exists():
                raise ValueError(f"{case}: directory build changed project files or produced a binary")
            results[case] = dict(build_exit=0, executable=False)
        else:
            results[case] = dict(build_exit=0, **inspect(binary, source, cwd, env))

    for kind, source in (("standalone", sample), ("workspace-file", entry)):
        relative = source.relative_to(work)
        exercise(kind + "-rel", work, relative, relative)
        exercise(kind + "-abs", work, source, source)
    bare = sample.relative_to(project)
    exercise("cache-first", project, bare, bare)
    exercise("standalone-cwd", shaped, sample.name, sample.name)
    exercise("short-hash", work, near, near)
    exercise("workspace-dir-rel", work, root.relative_to(work), None)
    exercise("workspace-dir-abs", work, root, None)
    exercise("workspace-app", root, "probe", ENTRY)
    fresh = work / "fresh" / CACHE / "work"
    workspace(fresh)
    exercise("workspace-cwd", fresh, None, ENTRY)
    return results


def timings(stderr, label, expected, oversize):
    events = [line.split() for line in stderr.splitlines() if line.startswith("simplex.time/v1 ")]
    hits = [value for _, name, _, _, value in events if name == "build.hit"]
    polish = sum(event[1] == "build.polish" for event in events)
    words = any(event[1] in ("key.words", "words.hit") for event in events)
    if oversize and words:
        raise ValueError(f"{label}: unexpected word cache access for oversized seal")
    if (hits, polish) != ([str(expected)], 1 - expected):
        raise ValueError(f"{label}: build.hit={hits}, polish={polish}, words={words}")
    return dict(build_hit=int(hits[0]), polish=polish, words_cache=words)


def seals(compiler, work):
    root = work / "consumer"
    app = workspace(root).parent
    (app / "simplex.toml").write_bytes(APP)
    env = environment(work / "home", root)
    seal = app / "seal.toml"
    binary = root / "probe"
    prefix = b"#" + b"x" * (LIMIT - 2)
    runs = []
    for case, tail, hits in (("limit", b"a", (0, 1)), ("last", b"b", (0, 1)), ("over", b"bc", (0, 0))):
        content = prefix + tail
        seal.write_bytes(content)
        for attempt, expected in enumerate(hits, 1):
            binary.unlink(missing_ok=True)
            stderr = build([compiler, "build"], root, env)
            label = f"{case} #{attempt}"
            cache = timings(stderr, label, expected, len(content) > LIMIT)
            probe = inspect(binary, ENTRY, root, env)
            if seal.read_bytes() != content or (runs and probe != runs[0]["probe"]):
                raise ValueError(f"{label}: seal or probe changed")
            runs.append(dict(case=case, attempt=attempt, bytes=len(content), build_exit=0,
                             seal_sha256=hashlib.sha256(content).hexdigest(), probe=probe, **cache))
    return runs


def check(compiler: Path, work: Path) -> dict:
    compiler = compiler.resolve(strict=True)
    work = work.resolve(strict=True)
    return dict(paths=paths(compiler, work), seals=seals(compiler, work))

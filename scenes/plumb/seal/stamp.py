import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib


def command(argv, cwd, env, check=True):
    return subprocess.run(
        argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
        capture_output=True, timeout=90, check=check,
    )


def executable(path, body):
    path.write_text(f"#!{sys.executable}\n{body}", encoding="utf-8")
    path.chmod(0o700)


def prepare(source, fixture, item):
    seat = item["seat"]
    version = item["marker"].removeprefix("v")
    workspace = source / "simplex.toml"
    lemma = source / "lemmas" / seat
    manifest = lemma / "simplex.toml"
    with workspace.open("rb") as stream:
        declaration = tomllib.load(stream)
    with manifest.open("rb") as stream:
        package = tomllib.load(stream)
    coordinate = package.get("lemma", {})
    if declaration.get("lemmas") != [seat]:
        raise ValueError("stamp requires a workspace declaring the selected lemma alone")
    if coordinate.get("channel") != "stable" or coordinate.get("version") != version:
        raise ValueError("stamp requires the lemma's stable coordinate at the marker version")
    if package.get("dependencies"):
        raise ValueError("stamp requires a dependency-free lemma for offline verification")

    shutil.copyfile(workspace, fixture / "simplex.toml")
    shutil.copytree(lemma, fixture / "lemmas" / seat, symlinks=True)
    (fixture / "plumb.toml").write_text(
        '[identity]\nns = "probe"\n\n[release]\n'
        'authority = "https://127.0.0.1:1"\n\n'
        f'[release.simplex]\nlemmas = ["{seat}"]\n',
        encoding="utf-8",
    )


def invoke(scratch, source, tools, item):
    seat = item["seat"]
    base = item["marker"]
    marker = base + "-rc.1"
    fixture = scratch / "repo"
    fixture.mkdir()
    prepare(source, fixture, item)
    git = shutil.which("git", path=os.defpath)
    if git is None:
        raise ValueError("git is required for the local stamp fixture")

    binaries = scratch / "bin"
    binaries.mkdir()
    home = scratch / "home"
    home.mkdir()
    upload = binaries / "upload"
    remote = scratch / "origin.git"
    executable(upload, f"""import os
import sys
if sys.argv[1:] != ["git@github.com", "git-upload-pack 'PerishLab/probe.git'"]:
    raise SystemExit("stamp transport accepts only fixture upload-pack")
os.execv({git!r}, [{git!r}, "upload-pack", {str(remote)!r}])
""")
    simplex = str(tools.simplex)
    seal = str(scratch / "seal")
    executable(binaries / "simplex", f"""import os
import shutil
import subprocess
import sys
args = sys.argv[1:]
if args == ["--version"]:
    os.execv({simplex!r}, [{simplex!r}, *args])
if args != ["seal", "lemmas/" + {seat!r}]:
    raise SystemExit("stamp fixture accepts only the selected Simplex seal")
with open({seal!r}, "xb") as capture:
    result = subprocess.run([{simplex!r}, *args], stdout=capture)
with open({seal!r}, "rb") as capture:
    shutil.copyfileobj(capture, sys.stdout.buffer)
sys.exit(result.returncode)
""")
    env = {
        "PATH": os.pathsep.join((str(binaries), os.defpath)),
        "HOME": str(home),
        "PLUMB_HOME": str(home / ".plumb"),
        "TMPDIR": str(scratch),
        "LC_ALL": "C",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_ALLOW_PROTOCOL": "file:ssh",
        "GIT_SSH": str(upload),
        "GIT_SSH_VARIANT": "simple",
    }
    command([git, "init", "-q", "-b", "main", "--template="], fixture, env)
    command([git, "add", "--force", "--", "plumb.toml", "simplex.toml", "lemmas"], fixture, env)
    command([
        git, "-c", "user.name=Seatrial", "-c", "user.email=seatrial@example.invalid",
        "commit", "-qm", "Stamp fixture",
    ], fixture, env)
    command([git, "branch", f"release/{base}"], fixture, env)
    command([git, "clone", "-q", "--bare", "--local", "--template=", fixture, remote], scratch, env)
    command([git, "remote", "add", "origin", "git@github.com:PerishLab/probe.git"], fixture, env)

    result = command([tools.plumb, "release", "stamp", "--dry-run", "--version", marker],
                     fixture, env, check=False)
    refs = [command([git, "tag", "--list"], repo, env).stdout for repo in (fixture, remote)]
    return result, any(refs)


def fingerprint(seal):
    if not seal.is_file():
        return dict(sha256=None, bytes=0)
    with seal.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return dict(sha256=digest, bytes=seal.stat().st_size)


def failure(error):
    detail = str(error)
    if isinstance(error, subprocess.SubprocessError) and error.stderr:
        detail += "\n" + error.stderr.decode("utf-8", "replace").strip()
    return dict(ok=False, code=None, sha256=None, bytes=0, detail=detail)


def observe(scratch, source, tools, item):
    seal = scratch / "seal"
    try:
        output, tagged = invoke(scratch, source, tools, item)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        return failure(error) | fingerprint(seal)

    evidence = fingerprint(seal)
    detail = (output.stdout + output.stderr).decode("utf-8", "replace").strip()
    marker = item["marker"] + "-rc.1"
    ok = output.returncode == 0
    if tagged:
        ok = False
        detail += "\nstamp dry-run created a tag in the fixture"
    elif ok and (not evidence["bytes"] or f"git tag -a {marker} " not in detail):
        ok = False
        detail += "\nstamp did not produce both a dry-run plan and a Simplex seal"
    return dict(ok=ok, code=output.returncode, detail=detail.strip(), **evidence)


def run(work: Path, source: Path, tools, item: dict) -> dict:
    try:
        paths = [work, source, tools.simplex, tools.plumb]
        if any(not path.is_absolute() for path in paths):
            raise ValueError("stamp requires absolute paths")
        if not re.fullmatch(r"[a-z][a-z0-9]*(?:\.[a-z][a-z0-9]*)?", item["seat"]):
            raise ValueError("invalid stamp seat")
        if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", item["marker"]):
            raise ValueError("stamp requires a stable base version")

        work.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="stamp-", dir=work) as directory:
            return observe(Path(directory), source, tools, item)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        return failure(error)

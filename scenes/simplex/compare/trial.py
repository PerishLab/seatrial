import hashlib
import json
import shutil
import subprocess
import tarfile
import tempfile
import time
import tomllib
from pathlib import Path


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sandbox(work, home, path):
    temp = work / "tmp"
    temp.mkdir(exist_ok=True)
    return {
        "HOME": str(work),
        "SIMPLEX_HOME": str(home),
        "TMPDIR": str(temp),
        "PATH": path,
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
    }


def excerpt(stdout, stderr):
    text = stderr.decode(errors="replace").strip()
    if not text:
        text = stdout.decode(errors="replace").strip()
    return text[:240]


def invoke(command, space, env, limit):
    start = time.monotonic()
    try:
        result = subprocess.run(command, cwd=space, env=env, capture_output=True, timeout=limit)
    except subprocess.TimeoutExpired as expired:
        return {
            "timed_out": True,
            "code": None,
            "stdout": expired.stdout or b"",
            "stderr": expired.stderr or b"",
            "seconds": round(time.monotonic() - start, 3),
            "limit": limit,
        }
    return {
        "timed_out": False,
        "code": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
        "seconds": round(time.monotonic() - start, 3),
        "limit": limit,
    }


def unpack(archive, target):
    with tarfile.open(archive, "r:") as bundle:
        bundle.extractall(target, filter="data")


def words(name):
    table = {"enigma": ["aad"], "keel": ["journal", "lsn"]}
    return list(table.get(name, []))


def workspace(space, name, terms):
    (space / "simplex.toml").write_text(
        f'schema = "simplex.workspace/v1"\nlemmas = ["{name}"]\napps = []\nterms = {json.dumps(terms)}\n'
    )


def parsed(outcome):
    raw = outcome["stdout"]
    try:
        data = tomllib.loads(raw.decode())
    except (ValueError, UnicodeError) as error:
        return {
            "status": "failed",
            "code": 0,
            "timed_out": False,
            "seconds": outcome["seconds"],
            "seal_bytes": len(raw),
            "seal_sha256": digest(raw),
            "api": "",
            "abi": "",
            "source": "",
            "detail": f"invalid seal toml: {error}",
        }
    return {
        "status": "passed",
        "code": 0,
        "timed_out": False,
        "seconds": outcome["seconds"],
        "seal_bytes": len(raw),
        "seal_sha256": digest(raw),
        "api": data.get("api", ""),
        "abi": data.get("abi", ""),
        "source": data.get("source", ""),
        "detail": "",
    }


def seal(compiler, specimen, work, path):
    with tempfile.TemporaryDirectory(dir=work) as folder:
        root = Path(folder)
        home = root / "home"
        space = root / "space"
        lemma = space / "lemmas" / specimen["name"]
        lemma.mkdir(parents=True)
        home.mkdir()
        unpack(specimen["source"], lemma)
        workspace(space, specimen["name"], specimen["terms"])
        outcome = invoke(
            [str(compiler), "seal", f"lemmas/{specimen['name']}"],
            space,
            sandbox(root, home, path),
            90,
        )
        if not outcome["timed_out"] and outcome["code"] == 0 and outcome["stdout"]:
            return parsed(outcome)
        detail = (
            f"seal timed out after {outcome['limit']}s"
            if outcome["timed_out"]
            else (excerpt(outcome["stdout"], outcome["stderr"]) or f"seal exit {outcome['code']}")
        )
        raw = outcome["stdout"]
        return {
            "status": "failed",
            "code": outcome["code"],
            "timed_out": outcome["timed_out"],
            "seconds": outcome["seconds"],
            "seal_bytes": len(raw),
            "seal_sha256": digest(raw) if raw else "",
            "api": "",
            "abi": "",
            "source": "",
            "detail": detail,
        }


def prepare(scene, specimen, space, home):
    store = home / "store" / specimen["coordinate"]
    store.mkdir(parents=True)
    shutil.copy(specimen["seal"], store / "seal.toml")
    shutil.copy(specimen["source"], store / "source.tar")
    app = space / "apps" / "probe"
    lemma = space / "lemmas" / "driver"
    app.mkdir(parents=True)
    lemma.mkdir(parents=True)
    name = specimen["name"]
    (space / "simplex.toml").write_text(
        'schema = "simplex.workspace/v1"\nlemmas = ["driver"]\napps = ["probe"]\n'
        f"terms = {json.dumps(words(name))}\n"
    )
    (lemma / "simplex.toml").write_text(
        'schema = "simplex.lemma/v1"\n[lemma]\nscope = "seatrial"\nname = "driver"\n'
        'version = "0.1.0"\nchannel = "stable"\n[dependencies]\n'
        f'{name} = {{ scope = "perish", name = "{name}", version = "{specimen["version"]}", channel = "stable" }}\n'
    )
    source = scene / "compare" / name
    shutil.copy(source / "main.sx", app / "main.sx")
    shutil.copy(source / "entry.sx", lemma / "entry.sx")


def execute(binary, space, env):
    outcome = invoke([str(binary)], space, env, 60)
    ok = not outcome["timed_out"] and outcome["code"] == 0
    detail = ""
    if outcome["timed_out"]:
        detail = f"probe timed out after {outcome['limit']}s"
    elif not ok:
        detail = excerpt(outcome["stdout"], outcome["stderr"]) or f"probe exit {outcome['code']}"
    raw = outcome["stdout"]
    return {
        "status": "passed" if ok else "failed",
        "code": outcome["code"],
        "timed_out": outcome["timed_out"],
        "seconds": outcome["seconds"],
        "output_sha256": digest(raw) if not outcome["timed_out"] else "",
        "output_bytes": len(raw) if not outcome["timed_out"] else 0,
        "reason": "",
        "detail": detail,
    }


def refuse(compiler, specimen, space, env):
    if "aad" not in words(specimen["name"]):
        return
    (space / "simplex.toml").write_text(
        'schema = "simplex.workspace/v1"\nlemmas = ["driver"]\napps = ["probe"]\nterms = []\n'
    )
    outcome = invoke(
        [str(compiler), "build", "apps/probe/main.sx", "-o", "blank", "--home", env["SIMPLEX_HOME"]],
        space,
        env,
        120,
    )
    (space / "simplex.toml").write_text(
        'schema = "simplex.workspace/v1"\nlemmas = ["driver"]\napps = ["probe"]\n'
        f'terms = {json.dumps(words(specimen["name"]))}\n'
    )
    text = (outcome["stderr"] or b"") + (outcome["stdout"] or b"")
    if outcome["timed_out"] or outcome["code"] == 0 or b"vocabulary" not in text:
        raise ValueError("probe missing aad must fail with vocabulary")


def consumer(compiler, specimen, config):
    with tempfile.TemporaryDirectory(dir=config["work"]) as folder:
        root = Path(folder)
        home = root / "home"
        space = root / "space"
        prepare(config["scene"], specimen, space, home)
        env = sandbox(root, home, config["path"])
        refuse(compiler, specimen, space, env)
        outcome = invoke(
            [str(compiler), "build", "apps/probe/main.sx", "-o", "probe", "--home", str(home)],
            space,
            env,
            120,
        )
        binary = space / "probe"
        if not outcome["timed_out"] and outcome["code"] == 0 and binary.is_file():
            raw = binary.read_bytes()
            built = {
                "status": "passed",
                "code": 0,
                "timed_out": False,
                "seconds": outcome["seconds"],
                "probe_sha256": digest(raw),
                "probe_bytes": len(raw),
                "detail": "",
            }
            return built, execute(binary, space, env)
        detail = (
            f"build timed out after {outcome['limit']}s"
            if outcome["timed_out"]
            else (excerpt(outcome["stdout"], outcome["stderr"]) or f"build exit {outcome['code']}")
        )
        reason = (
            "skipped because seal_read_build timed out"
            if outcome["timed_out"]
            else "skipped because seal_read_build failed"
        )
        built = {
            "status": "failed",
            "code": outcome["code"],
            "timed_out": outcome["timed_out"],
            "seconds": outcome["seconds"],
            "probe_sha256": "",
            "probe_bytes": 0,
            "detail": detail,
        }
        skipped = {
            "status": "not-run",
            "code": None,
            "timed_out": False,
            "seconds": 0.0,
            "output_sha256": "",
            "output_bytes": 0,
            "reason": reason,
            "detail": "",
        }
        return built, skipped


def specs(compiler, specimen, baseline, config):
    with tempfile.TemporaryDirectory(dir=config["work"]) as folder:
        root = Path(folder)
        home = root / "home"
        space = root / "space"
        lemma = space / "lemmas" / specimen["name"]
        lemma.mkdir(parents=True)
        home.mkdir()
        unpack(specimen["source"], lemma)
        workspace(space, specimen["name"], specimen["terms"])
        shutil.copytree(baseline["dir"], space / "specs")
        env = sandbox(root, home, config["path"])
        outcomes = {}
        for item in baseline["paths"]:
            outcome = invoke([str(compiler), "specs", f"specs/{item}"], space, env, 90)
            ok = not outcome["timed_out"] and outcome["code"] == 0
            detail = ""
            if outcome["timed_out"]:
                detail = f"specs timed out after {outcome['limit']}s"
            elif not ok:
                detail = excerpt(outcome["stdout"], outcome["stderr"]) or f"specs exit {outcome['code']}"
            outcomes[item] = {
                "status": "passed" if ok else "failed",
                "code": outcome["code"],
                "timed_out": outcome["timed_out"],
                "seconds": outcome["seconds"],
                "output_sha256": digest(outcome["stdout"]) if not outcome["timed_out"] else "",
                "detail": detail,
            }
        return outcomes

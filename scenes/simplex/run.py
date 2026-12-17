import argparse
import hashlib
import importlib
import json
import os
import shutil
import subprocess
import tarfile
import time
import tomllib
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def coordinate(name, pin):
    return dict(scope="perish", name=name, version=pin["version"], channel="stable")


def words(name):
    table = {"enigma": ["aad"], "keel": ["journal", "lsn"]}
    return list(table.get(name, []))


def confine(home):
    home = Path(home).resolve()
    root = home.parent
    temp = root / "tmp"
    temp.mkdir(exist_ok=True)
    return {
        "HOME": str(root),
        "SIMPLEX_HOME": str(home),
        "TMPDIR": str(temp),
        "PATH": "/usr/bin:/bin",
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
    }


def workspace(space, terms):
    (space / "simplex.toml").write_text(
        'schema = "simplex.workspace/v1"\nlemmas = ["driver"]\napps = ["probe"]\n'
        f"terms = {json.dumps(terms)}\n"
    )


class Evidence:
    def __init__(self, path):
        self.path = path
        self.data = dict(stage="tool", inputs=[])
        self.save()

    def save(self, **changes):
        self.data.update(changes)
        if self.path:
            with open(self.path, "a") as stream:
                stream.write(json.dumps(self.data) + "\n")

    def verified(self, meta):
        self.data["inputs"].append(dict(
            coordinate=meta["coordinate"],
            seal=meta["seal_sha256"],
            source=meta["source_sha256"],
            candidate=meta["origin"] == "candidate-source",
        ))
        self.save()


class Store:
    def __init__(self, scene, work, evidence):
        self.evidence = evidence
        self.pins = tomllib.loads((scene / "parcels.toml").read_text())
        self.home = (work / "simplex-home").resolve()
        self.parcels = {}
        self.builds = {}
        self.name = ""

    def stage(self, request):
        name = request["name"]
        pin = self.pins[name]
        if request != coordinate(name, pin):
            raise ValueError(f"unexpected dependency {request}")
        key = f"perish/{name}/{pin['version']}/stable"
        if key in self.parcels:
            return
        target = self.home / "store" / key
        target.mkdir(parents=True)
        origin = f"https://simplex.perish.uk/{key}"
        for file, field in (("seal.toml", "seal"), ("source.tar", "source")):
            url = f"{origin}/{file}"
            subprocess.run(["curl", "-fsSL", "--retry", "2", "--max-time", "30", url, "-o", target / file], check=True)
            if digest(target / file) != pin[field]:
                raise ValueError(f"digest mismatch for {url}")
        seal = tomllib.loads((target / "seal.toml").read_text())
        if seal["schema"] != "simplex.seal/v1" or seal["source"] != pin["source"] or not request.items() <= seal.items():
            raise ValueError(f"invalid seal for {key}")
        with tarfile.open(target / "source.tar", "r:") as archive:
            manifest = tomllib.load(archive.extractfile("simplex.toml"))
        if not request.items() <= manifest["lemma"].items():
            raise ValueError(f"invalid lemma for {key}")
        self.parcels[key] = dict(
            origin=origin,
            coordinate=key,
            seal_sha256=pin["seal"],
            source_sha256=pin["source"],
            api=seal["api"],
            abi=seal["abi"],
            source=seal["source"],
        )
        self.evidence.verified(self.parcels[key])
        for child in manifest.get("dependencies", {}).values():
            self.stage(child)

    def lay(self, scene, request, space):
        name = request["name"]
        app = space / "apps" / "probe"
        lemma = space / "lemmas" / "driver"
        app.mkdir(parents=True)
        lemma.mkdir(parents=True)
        workspace(space, words(name))
        fields = ", ".join(f'{key} = "{value}"' for key, value in request.items())
        (lemma / "simplex.toml").write_text(
            'schema = "simplex.lemma/v1"\n[lemma]\nscope = "seatrial"\nname = "driver"\n'
            'version = "0.1.0"\nchannel = "stable"\n[dependencies]\n'
            f"{name} = {{ {fields} }}\n"
        )
        if name != "keel":
            shutil.copy(scene / "files.sx", lemma)
        for source in (scene / name).glob("*.sx"):
            shutil.copy(source, app if source.name == "main.sx" else lemma)

    def compile(self, tool, home, space):
        home = Path(home).resolve()
        space = Path(space).resolve()
        subprocess.run(
            [str(tool), "build", "apps/probe/main.sx", "-o", "probe", "--home", str(home)],
            cwd=space,
            env=confine(home),
            check=True,
        )
        return digest(space / "probe")

    def refuse(self, tool, home, space):
        if "aad" not in words(self.name):
            return
        home = Path(home).resolve()
        space = Path(space).resolve()
        workspace(space, [])
        result = subprocess.run(
            [str(tool), "build", "apps/probe/main.sx", "-o", "blank", "--home", str(home)],
            cwd=space,
            env=confine(home),
            capture_output=True,
            text=True,
        )
        workspace(space, words(self.name))
        text = (result.stderr or "") + (result.stdout or "")
        if result.returncode == 0 or "vocabulary" not in text:
            raise ValueError("probe missing aad must fail with vocabulary")

    def forge(self, tool, request):
        name = request["name"]
        pin = self.pins[name]
        key = f"perish/{name}/{pin['version']}/stable"
        published = self.home / "store" / key
        root = (self.home.parent / "forge").resolve()
        home = (root / "home").resolve()
        space = (root / "space").resolve()
        lemma = space / "lemmas" / name
        lemma.mkdir(parents=True)
        shutil.copytree(self.home / "store", home / "store")
        with tarfile.open(published / "source.tar", "r:") as archive:
            archive.extractall(lemma, filter="data")
        manifest = tomllib.loads((lemma / "simplex.toml").read_text())
        terms = list(manifest.get("lemma", {}).get("terms", manifest.get("terms", [])))
        (space / "simplex.toml").write_text(
            f'schema = "simplex.workspace/v1"\nlemmas = ["{name}"]\napps = []\n'
            f'terms = {json.dumps(terms)}\n'
        )
        result = subprocess.run(
            [str(tool), "seal", f"lemmas/{name}"],
            cwd=space,
            env=confine(home),
            capture_output=True,
            check=True,
        )
        target = home / "store" / key
        target.mkdir(parents=True, exist_ok=True)
        (target / "seal.toml").write_bytes(result.stdout)
        shutil.copy(published / "source.tar", target / "source.tar")
        seal = tomllib.loads(result.stdout.decode())
        return home, dict(
            origin="candidate-source",
            coordinate=key,
            seal_sha256=hashlib.sha256(result.stdout).hexdigest(),
            source_sha256=pin["source"],
            api=seal.get("api", ""),
            abi=seal.get("abi", ""),
            source=seal.get("source", pin["source"]),
        )

    def record(self, label, meta, probe):
        self.builds[label] = dict(probe_sha256=probe, **meta)

    def build(self, tool, scene, name):
        self.name = name
        request = coordinate(name, self.pins[name])
        self.stage(request)
        self.evidence.save(stage="build")
        key = f"perish/{name}/{self.pins[name]['version']}/stable"
        published = Path("published").resolve()
        self.lay(scene, request, published)
        probe = self.compile(tool, self.home, published)
        self.evidence.save(probe_sha256=probe)
        self.refuse(tool, self.home, published)
        self.record("published", self.parcels[key], probe)
        shutil.copy(published / "probe", Path("probe").resolve())
        if name != "enigma":
            return
        home, meta = self.forge(tool, request)
        self.evidence.verified(meta)
        candidate = Path("candidate").resolve()
        self.lay(scene, request, candidate)
        probe = self.compile(tool, home, candidate)
        self.refuse(tool, home, candidate)
        self.record("candidate", meta, probe)


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("work", type=Path)
    parser.add_argument("lane")
    parser.add_argument("scene", type=Path)
    parser.add_argument("compiler", type=Path)
    parser.add_argument("image")
    parser.add_argument("case")
    parser.add_argument("evidence", nargs="?")
    args = parser.parse_args()
    evidence = Evidence(args.evidence)
    try:
        execute(args, evidence)
    except subprocess.CalledProcessError as error:
        evidence.save(child_exit=error.returncode)
        raise
    evidence.save(stage="complete")


def execute(args, evidence):
    case = args.case
    started = time.monotonic()
    name = case.removeprefix("simplex-")
    scene = args.scene
    work = (args.work / case).resolve()
    work.mkdir()
    os.chdir(work)
    store = Store(scene, work, evidence)
    compiler = digest(args.compiler)
    evidence.save(tool_sha256=compiler)
    identity = subprocess.check_output([args.compiler, "--version"], text=True).strip()
    evidence.save(stage="fetch")
    store.build(args.compiler, scene, name)
    report = dict(
        case=case,
        lane=args.lane,
        compiler=dict(version=identity, sha256=compiler),
        parcels=store.parcels,
        builds=store.builds,
        probe_sha256=digest(Path("probe")),
        qualification_scope="--scenes local development observation only. Formal Depot qualification tracked in #168",
    )
    evidence.save(stage="run")
    trial = importlib.import_module(f"{name}.trial")
    report.update(trial.run(args.lane, args.image, scene / name))
    report.update(passed=True, elapsed_ms=round((time.monotonic() - started) * 1000))
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    run()

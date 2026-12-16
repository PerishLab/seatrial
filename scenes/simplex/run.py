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


class Store:
    def __init__(self, scene, work):
        self.pins = tomllib.loads((scene / "parcels.toml").read_text())
        self.home = work / "simplex-home"
        self.parcels = {}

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
        for file, field in (("seal.toml", "seal"), ("source.tar", "source")):
            url = f"https://simplex.perish.uk/{key}/{file}"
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
        self.parcels[key] = dict(seal_sha256=pin["seal"], source_sha256=pin["source"], api=seal["api"], abi=seal["abi"])
        for child in manifest.get("dependencies", {}).values():
            self.stage(child)

    def build(self, tool, scene, name):
        request = coordinate(name, self.pins[name])
        self.stage(request)
        app = Path("apps/probe")
        lemma = Path("lemmas/driver")
        app.mkdir(parents=True)
        lemma.mkdir(parents=True)
        terms = ["journal", "lsn"] if name == "keel" else []
        Path("simplex.toml").write_text(
            'schema = "simplex.workspace/v1"\nlemmas = ["driver"]\napps = ["probe"]\n'
            f'terms = {json.dumps(terms)}\n'
        )
        fields = ", ".join(f'{key} = "{value}"' for key, value in request.items())
        (lemma / "simplex.toml").write_text(
            'schema = "simplex.lemma/v1"\n[lemma]\nscope = "seatrial"\nname = "driver"\n'
            'version = "0.1.0"\nchannel = "stable"\n[dependencies]\n'
            f'{name} = {{ {fields} }}\n'
        )
        if name != "keel":
            shutil.copy(scene / "files.sx", lemma)
        for source in (scene / name).glob("*.sx"):
            shutil.copy(source, app if source.name == "main.sx" else lemma)
        subprocess.run([tool, "build", app / "main.sx", "-o", "probe", "--home", self.home], check=True)


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("work", type=Path)
    parser.add_argument("lane")
    parser.add_argument("scene", type=Path)
    parser.add_argument("compiler", type=Path)
    parser.add_argument("image")
    parser.add_argument("case")
    args = parser.parse_args()
    case = args.case
    started = time.monotonic()
    name = case.removeprefix("simplex-")
    scene = args.scene
    work = args.work / case
    work.mkdir()
    os.chdir(work)
    store = Store(scene, work)
    identity = subprocess.check_output([args.compiler, "--version"], text=True).strip()
    store.build(args.compiler, scene, name)
    report = dict(case=case, lane=args.lane, compiler=dict(version=identity, sha256=digest(args.compiler)),
                  parcels=store.parcels, probe_sha256=digest(Path("probe")),
                  qualification_scope="--scenes local development observation only. Formal Depot qualification tracked in #168")
    trial = importlib.import_module(f"{name}.trial")
    report.update(trial.run(args.lane, args.image, scene / name))
    report.update(passed=True, elapsed_ms=round((time.monotonic() - started) * 1000))
    print(json.dumps(report, sort_keys=True))


run()

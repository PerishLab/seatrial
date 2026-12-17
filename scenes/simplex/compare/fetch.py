import hashlib
import json
import subprocess
import tarfile
import tomllib
from pathlib import Path


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pull(url, target, env):
    command = ["curl", "-fsSL", "--retry", "2", "--max-time", "30", url, "-o", str(target)]
    subprocess.run(command, env=env, check=True, capture_output=True)


def verify(data, expected, label):
    actual = digest(data)
    if actual != expected:
        raise ValueError(f"digest mismatch for {label}: expected {expected}, got {actual}")
    return actual


def parcel(name, pin, root, env):
    version = pin["version"]
    key = f"perish/{name}/{version}/stable"
    folder = root / "parcels" / name
    folder.mkdir(parents=True)
    for filename, field in (("seal.toml", "seal"), ("source.tar", "source")):
        url = f"https://simplex.perish.uk/{key}/{filename}"
        target = folder / filename
        pull(url, target, env)
        verify(target.read_bytes(), pin[field], url)
    seal = tomllib.loads((folder / "seal.toml").read_text())
    want = dict(scope="perish", name=name, version=version, channel="stable")
    if seal.get("schema") != "simplex.seal/v1" or seal.get("source") != pin["source"] or not want.items() <= seal.items():
        raise ValueError(f"invalid seal for {key}")
    with tarfile.open(folder / "source.tar", "r:") as bundle:
        manifest = tomllib.load(bundle.extractfile("simplex.toml"))
    lemma = manifest.get("lemma", {})
    if not want.items() <= lemma.items():
        raise ValueError(f"invalid lemma manifest for {key}")
    return {
        "name": name,
        "coordinate": key,
        "version": version,
        "seal": folder / "seal.toml",
        "source": folder / "source.tar",
        "terms": list(lemma.get("terms", [])),
        "info": {
            "origin": f"https://simplex.perish.uk/{key}",
            "coordinate": key,
            "seal_sha256": pin["seal"],
            "seal_bytes": (folder / "seal.toml").stat().st_size,
            "source_sha256": pin["source"],
            "api": seal["api"],
            "abi": seal["abi"],
            "source": seal["source"],
        },
    }


def extract(archive, entry, target):
    with tarfile.open(archive, "r:") as bundle:
        member = bundle.getmember(entry["path"])
        if not member.isfile():
            raise ValueError(f"spec member is not a regular file: {entry['path']}")
        raw = bundle.extractfile(member).read()
    verify(raw, entry["digest"], entry["path"])
    if len(raw) != entry["size"]:
        raise ValueError(f"size mismatch for spec {entry['path']}")
    destination = target / entry["path"]
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(raw)
    return {"path": entry["path"], "digest": entry["digest"], "size": entry["size"]}


def baseline(config, root, env):
    base = config["baseline"]
    folder = root / "baseline"
    folder.mkdir(parents=True)
    url = f"{base['authority']}/v1/{base['ns']}/baselines/{base['version']}.json"
    manifest = folder / "baseline.json"
    pull(url, manifest, env)
    verify(manifest.read_bytes(), base["manifest"], url)
    parsed = json.loads(manifest.read_text())
    if parsed.get("schema") != "specs.seal/v1" or parsed.get("digest") != base["digest"] or parsed.get("size") != base["size"]:
        raise ValueError("baseline seal metadata mismatch")
    if parsed.get("version") != base["version"] or parsed.get("audit") != base["audit"]:
        raise ValueError("baseline version or audit mismatch")
    members = {item["path"]: item for item in parsed.get("members", [])}
    archive = folder / "specs.tar"
    blob = f"{base['authority']}/v1/objects/{base['digest']}"
    pull(blob, archive, env)
    verify(archive.read_bytes(), base["digest"], blob)
    if archive.stat().st_size != base["size"]:
        raise ValueError("baseline archive size mismatch")
    specs = folder / "specs"
    specs.mkdir()
    checked = []
    for entry in config["specs"]:
        listed = members.get(entry["path"])
        if not listed or listed.get("digest") != entry["digest"] or listed.get("size") != entry["size"]:
            raise ValueError(f"baseline member mismatch for {entry['path']}")
        checked.append(extract(archive, entry, specs))
    return {
        "dir": specs,
        "paths": [entry["path"] for entry in config["specs"]],
        "info": {
            "url": url,
            "version": base["version"],
            "audit": base["audit"],
            "manifest_sha256": base["manifest"],
            "digest": base["digest"],
            "size": base["size"],
            "specs": checked,
        },
    }


def load(scene, root, env):
    pins = tomllib.loads((scene / "parcels.toml").read_text())
    config = tomllib.loads((scene / "compare" / "baseline.toml").read_text())
    parcels = {name: parcel(name, pins[name], root, env) for name in ("enigma", "keel")}
    specs = baseline(config, root, env)
    return parcels, specs

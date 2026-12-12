import hashlib
import json
import os
import re
import subprocess
import sys
import tarfile
import urllib.request


def environment(work):
    return dict(HOME=str(work), SIMPLEX_HOME=str(work / "simplex"), PATH=os.defpath,
                GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                GIT_TERMINAL_PROMPT="0", GITHUB_OUTPUT=str(work / "output"))


def receipt(coordinate):
    url = f"https://simplex.perish.uk/{coordinate}/seal.toml"
    request = urllib.request.Request(url, headers={"User-Agent": "seatrial-seal/1"})
    with urllib.request.urlopen(request, timeout=20) as reply:
        data = reply.read(1048577)
    if not data or len(data) > 1048576:
        raise ValueError("invalid public seal length")
    return hashlib.sha256(data).hexdigest()


def unpack(archive, root):
    with tarfile.open(archive, "r:") as bundle:
        entries = bundle.getmembers()
        commit = bundle.pax_headers.get("comment", "")
        if not re.fullmatch("[0-9a-f]{40}", commit):
            raise ValueError("use git archive of a specific Wharf commit")
        for entry in entries:
            if entry.name.split("/")[0] not in ("scripts", "lib", "resources"):
                raise ValueError("expected the Wharf workflow CLI archive")
            if not (entry.isfile() or entry.isdir()):
                raise ValueError("unexpected archive member")
        bundle.extractall(root, filter="data")
    return commit


def check(work, source, item, expected):
    root = work / "wharf"
    seat = item["seat"]
    key = item["coordinate"]
    cmd = [sys.executable, "-B", "-m", "scripts.media", "simplex-plan",
           "--source", source, "--repository", f"PerishLab/{seat}",
           "--marker", item["marker"], "--commit", item["commit"], "--tree", item["tree"]]
    result = subprocess.run(cmd, cwd=root, env=environment(work), capture_output=True, timeout=60)
    evidence = dict(code=result.returncode, ok=False, coordinate=key)
    if result.returncode:
        lines = result.stderr.decode(errors="replace").splitlines()
        evidence["detail"] = lines[-1][:300] if lines else "Wharf rejected the input"
        return evidence
    plan = json.loads(result.stdout)
    lemma, = plan["lemmas"]
    if lemma["coordinate"] != key or lemma["seat"] != seat:
        raise ValueError("Wharf returned a different Lemma")
    if not lemma["published"] or plan["decision"] != "skip":
        evidence["detail"] = "no published reference, Wharf cannot check a local parcel via simplex-plan"
        return evidence
    observed = receipt(key)
    evidence.update(sha256=observed, source=lemma["source"], api=lemma["api"], abi=lemma["abi"],
                    comparison="immutable registry reference")
    if observed != expected:
        evidence["detail"] = "registry seal differs from the produced seal"
        return evidence
    evidence["ok"] = True
    return evidence

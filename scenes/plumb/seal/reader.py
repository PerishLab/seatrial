import json
import os
import re
import subprocess
import sys
import tarfile


def environment(work):
    return dict(HOME=str(work), SIMPLEX_HOME=str(work / "simplex"), PATH=os.defpath,
                GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                GIT_TERMINAL_PROMPT="0", GIT_CEILING_DIRECTORIES=str(work))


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


def digest(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) is not None


def check(work, item, expected):
    coordinate = item["coordinate"]
    parts = coordinate.split("/")
    if len(parts) != 4 or any(part in ("", ".", "..") for part in parts):
        raise ValueError("expected a four-part Simplex coordinate")
    parcel = work / "simplex" / "store" / coordinate
    cmd = [sys.executable, "-B", "-m", "scripts.selfcheck", "simplex-parcel",
           "--reference", coordinate, "--source", str(parcel)]
    result = subprocess.run(cmd, cwd=work / "wharf", env=environment(work),
                            capture_output=True, timeout=60)
    try:
        report = json.loads(result.stdout)
    except (ValueError, UnicodeError) as error:
        raise ValueError(f"Wharf simplex-parcel returned no valid JSON (exit {result.returncode})") from error
    if not isinstance(report, dict) or report.get("schema") != "wharf.simplex-parcel/v1":
        raise ValueError("Wharf simplex-parcel returned an unexpected report schema")
    if report.get("coordinate") != coordinate:
        raise ValueError("Wharf simplex-parcel returned a different coordinate")
    if not digest(report.get("tool")):
        raise ValueError("Wharf simplex-parcel returned an invalid tool digest")

    stage = report.get("stage")
    ok = report.get("ok")
    if ok is False and result.returncode == 2 and stage in ["input", "source.tar", "seal.toml", "seal", "source"]:
        detail = report.get("detail")
        if not isinstance(detail, str) or not detail.strip():
            detail = f"Wharf rejected the parcel at {stage}"
    elif ok is True and result.returncode == 0 and stage == "passed":
        if not all(digest(report.get(field)) for field in ["seal", "source", "api", "abi"]):
            raise ValueError("Wharf simplex-parcel returned invalid parcel digests")
        if report["seal"] != expected["sha256"]:
            detail = "Wharf seal digest differs from the produced seal"
        elif report["source"] != expected["source"]:
            detail = "Wharf archive digest differs from the produced archive"
        else:
            detail = ""
    else:
        raise ValueError(f"Wharf simplex-parcel returned an inconsistent status (exit {result.returncode})")

    return dict(ok=not detail, code=result.returncode, sha256=report.get("seal"),
                source=report.get("source"), detail=detail[:300], coordinate=coordinate,
                tool=report["tool"], stage=stage, api=report.get("api"), abi=report.get("abi"))

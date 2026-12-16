def difference(specimen, stage, kind, detail):
    return {"specimen": specimen, "stage": stage, "kind": kind, "detail": detail}


def describe(outcome):
    if outcome.get("timed_out"):
        return f"failed ({outcome.get('detail') or 'timed out'})"
    if outcome["status"] == "not-run":
        return f"not-run ({outcome.get('reason') or 'skipped'})"
    return f"{outcome['status']} (code {outcome['code']})"


def blank(reason):
    return {"status": "not-run", "code": None, "timed_out": False, "seconds": 0.0, "reason": reason, "detail": ""}


def skeleton(scale, coordinate, paths, reason):
    entries = {}
    for item in paths:
        entries[item] = {
            "status": "not-run",
            "reason": reason,
            "formal": blank(reason),
            "candidate": blank(reason),
            "compatible": False,
            "seconds": 0.0,
            "differences": [],
        }
    return {
        "scale": scale,
        "coordinate": coordinate,
        "status": "not-run",
        "reason": reason,
        "compatible": False,
        "seconds": 0.0,
        "differences": [],
        "stages": {
            "seal_capacity": {
                "status": "not-run",
                "reason": reason,
                "formal": blank(reason),
                "candidate": blank(reason),
                "compatible": False,
                "evolution_note": "",
                "seconds": 0.0,
                "differences": [],
            },
            "seal_read_build": {
                "status": "not-run",
                "reason": reason,
                "formal": blank(reason),
                "candidate": blank(reason),
                "binary_identical": False,
                "compatible": False,
                "seconds": 0.0,
                "differences": [],
            },
            "runtime_behavior": {
                "status": "not-run",
                "reason": reason,
                "probe": {
                    "status": "not-run",
                    "reason": reason,
                    "formal": blank(reason),
                    "candidate": blank(reason),
                    "compatible": False,
                    "seconds": 0.0,
                    "differences": [],
                },
                "specs": entries,
                "compatible": False,
                "seconds": 0.0,
                "differences": [],
            },
        },
    }


def stamp(node, reason):
    if node.get("status") != "not-run":
        return
    node["reason"] = reason
    for key in ("formal", "candidate"):
        leaf = node.get(key)
        if isinstance(leaf, dict) and leaf.get("status") == "not-run":
            leaf["reason"] = reason


def unfinished(specimens, reason):
    for entry in specimens.values():
        if entry.get("status") == "not-run":
            entry["reason"] = reason
        elif entry.get("status") == "running":
            entry["status"] = "failed"
            entry["reason"] = reason
        stages = entry.get("stages", {})
        for key in ("seal_capacity", "seal_read_build"):
            if key in stages:
                stamp(stages[key], reason)
        behavior = stages.get("runtime_behavior")
        if isinstance(behavior, dict):
            stamp(behavior, reason)
            if isinstance(behavior.get("probe"), dict):
                stamp(behavior["probe"], reason)
            for item in behavior.get("specs", {}).values():
                stamp(item, reason)


def capacity(name, formal, candidate, evolution):
    diffs = []
    note = ""
    if formal["status"] != "passed" or candidate["status"] != "passed":
        diffs.append(
            difference(
                name,
                "seal_capacity",
                "status_mismatch",
                f"formal {describe(formal)}, candidate {describe(candidate)}",
            )
        )
    else:
        for field in ("source", "api"):
            if formal[field] != candidate[field]:
                diffs.append(
                    difference(
                        name,
                        "seal_capacity",
                        f"{field}_digest_mismatch",
                        f"formal {field} {formal[field][:16]} != candidate {candidate[field][:16]}",
                    )
                )
        if formal["abi"] != candidate["abi"]:
            if evolution:
                note = f"declared abi evolution ({evolution}): formal {formal['abi'][:16]} vs candidate {candidate['abi'][:16]}"
            else:
                diffs.append(
                    difference(
                        name,
                        "seal_capacity",
                        "abi_digest_mismatch",
                        f"formal abi {formal['abi'][:16]} != candidate {candidate['abi'][:16]} (set SIMPLEX_SEAL_EVOLUTION if intentional)",
                    )
                )
    return {
        "status": "passed" if not diffs else "failed",
        "reason": "",
        "formal": formal,
        "candidate": candidate,
        "compatible": not diffs,
        "evolution_note": note,
        "seconds": round(formal["seconds"] + candidate["seconds"], 3),
        "differences": diffs,
    }


def build(name, formal, candidate):
    diffs = []
    if formal["status"] != "passed" or candidate["status"] != "passed":
        diffs.append(
            difference(
                name,
                "seal_read_build",
                "status_mismatch",
                f"formal {describe(formal)}, candidate {describe(candidate)}",
            )
        )
    same = bool(formal["probe_sha256"]) and formal["probe_sha256"] == candidate["probe_sha256"]
    return {
        "status": "passed" if not diffs else "failed",
        "reason": "",
        "formal": formal,
        "candidate": candidate,
        "binary_identical": same,
        "compatible": not diffs,
        "seconds": round(formal["seconds"] + candidate["seconds"], 3),
        "differences": diffs,
    }


def probe(name, formal, candidate):
    diffs = []
    if formal["status"] != "passed" or candidate["status"] != "passed":
        diffs.append(
            difference(
                name,
                "runtime_behavior",
                "probe_status_mismatch",
                f"formal {describe(formal)}, candidate {describe(candidate)}",
            )
        )
    elif formal["output_sha256"] != candidate["output_sha256"] or formal["output_bytes"] != candidate["output_bytes"]:
        diffs.append(
            difference(
                name,
                "runtime_behavior",
                "probe_output_mismatch",
                f"formal output {formal['output_sha256'][:16]} != candidate {candidate['output_sha256'][:16]}",
            )
        )
    return {
        "status": "passed" if not diffs else "failed",
        "reason": "",
        "formal": formal,
        "candidate": candidate,
        "compatible": not diffs,
        "seconds": round(formal["seconds"] + candidate["seconds"], 3),
        "differences": diffs,
    }


def spec(name, item, formal, candidate):
    diffs = []
    if formal["status"] != "passed" or candidate["status"] != "passed":
        diffs.append(
            difference(
                name,
                "runtime_behavior",
                "spec_status_mismatch",
                f"{item}: formal {describe(formal)}, candidate {describe(candidate)}",
            )
        )
    elif formal["output_sha256"] != candidate["output_sha256"]:
        diffs.append(
            difference(
                name,
                "runtime_behavior",
                "spec_output_mismatch",
                f"{item}: formal output {formal['output_sha256'][:16]} != candidate {candidate['output_sha256'][:16]}",
            )
        )
    return {
        "status": "passed" if not diffs else "failed",
        "reason": "",
        "formal": formal,
        "candidate": candidate,
        "compatible": not diffs,
        "seconds": round(formal["seconds"] + candidate["seconds"], 3),
        "differences": diffs,
    }


def runtime(name, first, second, extra):
    checked = probe(name, first, second)
    diffs = list(checked["differences"])
    seconds = checked["seconds"]
    entries = {}
    for item, pair in extra.items():
        outcome = spec(name, item, pair["formal"], pair["candidate"])
        entries[item] = outcome
        diffs.extend(outcome["differences"])
        seconds += outcome["seconds"]
    return {
        "status": "passed" if not diffs else "failed",
        "reason": "",
        "probe": checked,
        "specs": entries,
        "compatible": not diffs,
        "seconds": round(seconds, 3),
        "differences": diffs,
    }

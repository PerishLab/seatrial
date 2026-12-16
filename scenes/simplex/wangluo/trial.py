import subprocess
import time
from pathlib import Path


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True).strip()


def ready(name):
    for attempt in range(100):
        if "READY" in docker("logs", name).splitlines():
            template = "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}"
            return docker("inspect", "--format", template, name)
        if docker("inspect", "--format", "{{.State.Running}}", name) != "true":
            break
        time.sleep(0.1)
    raise ValueError(f"failed to start {name}")


def mount(source, target, readonly=True):
    option = ",readonly" if readonly else ""
    return ["--mount", f"type=bind,source={source.absolute()},target={target}{option}"]


def stamp(lines, prefix):
    for line in lines:
        if line.startswith(prefix + " "):
            return int(line.split()[-1])
    raise ValueError(f"missing resolver evidence for {prefix}")


def evidence(peer, silent, api, objects):
    logs = docker("logs", peer).splitlines()
    dropped = docker("logs", silent).splitlines()
    query = b"".join(bytes([len(label)]) + label.encode() for label in api.split("."))
    question = (query + bytes([0, 0, 1, 0, 1])).hex()
    wait = stamp(logs, f"DNS udp {api}") - stamp(dropped, f"silent {question}")
    retry = stamp(logs, f"DNS tcp {objects}") - stamp(logs, f"DNS truncated {objects}")
    if wait <= 0 or retry <= 0 or "request GET /wait" not in logs:
        raise ValueError("invalid DNS fallback order or missing timeout request")
    return {"silent-to-secondary": dict(passed=True, elapsed_ms=wait / 1000000),
            "udp-truncated-to-tcp": dict(passed=True, elapsed_ms=retry / 1000000)}


def run(lane, image, scene):
    network = ["--network", lane, "--label", "perish.owner=seatrial", "--label", f"perish.lane={lane}"]
    api = f"api.{lane}.internal"
    objects = f"s3.{lane}.internal"
    peer = lane + "-peer"
    silent = lane + "-silent"
    folder = Path("trial")
    folder.mkdir()
    services = []
    try:
        for name, script, args in ((peer, "peer.py", [api, objects]), (silent, "silent.py", [])):
            services.append(docker("run", "-d", "--name", name, *network, *mount(scene, "/peer"),
                                   *mount(folder, "/trial", False), "--entrypoint", "/usr/bin/python3",
                                   image, "-B", f"/peer/{script}", *args))
        address = ready(peer)
        first = ready(silent)
        config = Path("resolv.conf")
        results = {}
        for mode in ["rest", "post", "wrong", "unknown", "object", "stream", "timeout"]:
            servers = f"nameserver {first}\n" if mode == "rest" else ""
            config.write_text(servers + f"nameserver {address}\n")
            started = time.monotonic()
            docker("run", "--rm", *network, "--security-opt", "seccomp=unconfined",
                   "--ulimit", "stack=33554432:33554432", *mount(folder, "/trial"),
                   *mount(config, "/etc/resolv.conf"), *mount(Path("probe"), "/probe"),
                   "--entrypoint", "/probe", image, mode, objects if mode == "object" else api)
            results[mode] = dict(passed=True, elapsed_ms=round((time.monotonic() - started) * 1000))
        results.update(evidence(peer, silent, api, objects))
        return dict(osistack="PerishLab/osistack retirement observation", runtime=image,
                    checks=results, request_budget_ms=250, tls="1.3", alpn="http/1.1")
    except Exception:
        for service in services:
            print(docker("logs", service), flush=True)
        raise
    finally:
        if services:
            docker("rm", "-f", *services)

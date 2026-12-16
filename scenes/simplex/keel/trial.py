import os
import random
import signal
import subprocess
import time
from pathlib import Path


def recover():
    receipt = subprocess.check_output(["./probe", "verify"], text=True)
    fields = {name: int(value) for name, value in (line.split() for line in receipt.splitlines())}
    if set(fields) != {"ROOT", "CHECK", "SPILL", "PENDING", "RECOVER"} or fields["CHECK"] > fields["RECOVER"]:
        raise ValueError(f"invalid recovery receipt {fields}")
    return fields


def observe(child, phase, count, delay):
    trace = []
    commits = 0
    for line in child.stdout:
        trace.append(line)
        commits += line.startswith("COMMIT ")
        if line.startswith(f"{phase} ") and commits >= count:
            time.sleep(delay)
            os.kill(child.pid, signal.SIGKILL)
            break
    trace.extend(child.stdout)
    if child.wait(timeout=5) != -signal.SIGKILL:
        raise ValueError(f"writer stopped before SIGKILL {trace[-4:]}")
    return [int(line.split()[1]) for line in trace if line.startswith("COMMIT ")]


def interrupt(phase, count, delay):
    with subprocess.Popen(["./probe", "write"], stdout=subprocess.PIPE, text=True) as child:
        try:
            return observe(child, phase, count, delay)
        finally:
            if child.poll() is None:
                child.kill()


def cycle(prior, phase, randomizer):
    count = randomizer.randint(3, 6)
    delay = randomizer.uniform(0, 0.00015)
    acknowledged = interrupt(phase, count, delay)
    after = recover()
    if after != recover():
        raise ValueError("replay changed across independent reopens")
    start = prior["RECOVER"] + 1
    if len(acknowledged) < count or acknowledged != list(range(start, start + len(acknowledged))):
        raise ValueError("missing or discontinuous commit receipts")
    if after["ROOT"] < prior["ROOT"] or after["CHECK"] < prior["CHECK"] or not after["SPILL"]:
        raise ValueError(f"invalid checkpoint progression {prior} -> {after}")
    if after["RECOVER"] not in {acknowledged[-1], acknowledged[-1] + 1}:
        raise ValueError(f"lost committed data or invented writes {acknowledged} -> {after}")
    return dict(target=phase, delay_us=round(delay * 1000000), acknowledged=acknowledged, recovery=after)


def run(lane, image, scene):
    Path("data").mkdir()
    subprocess.run(["./probe", "init"], check=True)
    prior = recover()
    if prior["RECOVER"]:
        raise ValueError("nonempty initial store")
    seed = int.from_bytes(os.urandom(8), "big")
    randomizer = random.Random(seed)
    phases = ["WRITE", "WRITE", "DATA", "DATA", "ROOT", "ROTATE"]
    randomizer.shuffle(phases)
    rounds = []
    for phase in phases:
        result = cycle(prior, phase, randomizer)
        rounds.append(result)
        prior = result["recovery"]
    if prior["ROOT"] < 2 or not any(r["recovery"]["CHECK"] < r["recovery"]["RECOVER"] for r in rounds):
        raise ValueError("missing alternating roots or WAL replay")
    return dict(seed=seed, rounds=rounds)

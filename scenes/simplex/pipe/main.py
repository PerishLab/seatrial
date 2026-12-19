import argparse
import array
import ctypes
import fcntl
import json
import os
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import termios
import time
from pathlib import Path

from run import Evidence, confine, digest


CAPACITY = 4096
FAULT = 42
TIMEOUT = 4
ADOPT = 36
FIELDS = {"SigBlk", "SigIgn", "SigCgt", "SigPnd", "ShdPnd"}
MODES = ["default", "blocked", "pending", "ignored"]


def supervise():
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(ADOPT, 1, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "cannot supervise the consumer's children")


def reap(sample):
    adopted = sample["adopted"] = []
    end = time.monotonic() + TIMEOUT
    while True:
        try:
            pid, status = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            return
        if pid:
            adopted.append(os.waitstatus_to_exitcode(status))
        elif time.monotonic() < end:
            time.sleep(0.01)
        else:
            raise TimeoutError("a descendant outlived the probe")


def configure(mode):
    mask = {signal.SIGUSR1}
    if mode in ("blocked", "pending"):
        mask.add(signal.SIGPIPE)
    signal.pthread_sigmask(signal.SIG_SETMASK, mask)
    signal.signal(signal.SIGPIPE, signal.SIG_IGN if mode == "ignored" else signal.SIG_DFL)
    if mode == "pending":
        os.kill(os.getpid(), signal.SIGPIPE)


def state(pid):
    lines = Path(f"/proc/{pid}/status").read_text().splitlines()
    bits = {key: int(value, 16) for key, value in (line.split(":", 1) for line in lines)
            if key in FIELDS}
    pipe = 1 << (signal.SIGPIPE - 1)
    return dict(mask=bits["SigBlk"], ignored=bool(bits["SigIgn"] & pipe), caught=bool(bits["SigCgt"] & pipe),
                thread_pending=bool(bits["SigPnd"] & pipe), shared_pending=bool(bits["ShdPnd"] & pipe))


def ready(stream):
    if not select.select([stream], [], [], TIMEOUT)[0]:
        raise TimeoutError("pipe did not become readable")


def checkpoint(child, sample, phase, marker):
    ready(child.stderr)
    received = os.read(child.stderr.fileno(), 1)
    if received != marker:
        if not received:
            child.wait(timeout=TIMEOUT)
        raise ValueError(f"{phase}: expected {marker!r}, received {received!r}")
    sample[phase] = state(child.pid)
    os.write(child.stdin.fileno(), marker)


def monitor(child, reader, sample, short):
    try:
        checkpoint(child, sample, "before", b"B")
        if short:
            ready(reader)
            count = array.array("i", [0])
            fcntl.ioctl(reader, termios.FIONREAD, count, True)
            sample["queued"] = count[0]
            reader.close()
            checkpoint(child, sample, "after_short", b"S")
        checkpoint(child, sample, "after_error", b"E")
        child.wait(timeout=TIMEOUT)
    finally:
        if child.poll() is None:
            child.kill()
        sample["exit"] = child.wait(timeout=TIMEOUT)


def observe(command, sample, **options):
    read, write = os.pipe()
    with os.fdopen(read, "rb") as reader, os.fdopen(write, "wb") as writer:
        short = command[1] == "short"
        if short:
            sample["capacity"] = fcntl.fcntl(writer, fcntl.F_SETPIPE_SZ, CAPACITY)
            if sample["capacity"] != CAPACITY:
                raise ValueError("unexpected pipe capacity")
        else:
            reader.close()
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=writer, stderr=subprocess.PIPE,
                              **options) as child:
            writer.close()
            monitor(child, reader, sample, short)


def trial(command, mode, sample, **options):
    name = command[1]
    options["preexec_fn"] = lambda: configure(mode)
    if name in ("echo", "early"):
        result = subprocess.run(command, capture_output=True, timeout=TIMEOUT, **options)
        sample.update(exit=result.returncode, stderr=result.stderr[-256:].hex())
        if len(result.stdout) == 3:
            sample["read"], sample["wait_code"], sample["wait_signal"] = result.stdout
        else:
            sample["stdout"] = result.stdout[-256:].hex()
        if name == "echo":
            return dict(exit=0, read=65, wait_code=0, wait_signal=0, stderr="")
        return dict(exit=FAULT, read=82, wait_code=23, wait_signal=0, stderr="")
    observe(command, sample, **options)
    blocked = mode in ("blocked", "pending")
    mask = (1 << (signal.SIGUSR1 - 1)) | ((1 << (signal.SIGPIPE - 1)) if blocked else 0)
    before = dict(mask=mask, ignored=mode == "ignored", caught=False,
                  thread_pending=False, shared_pending=mode == "pending")
    after = dict(before, thread_pending=blocked)
    expected = dict(exit=FAULT, before=before, after_error=after)
    if name == "short":
        expected.update(queued=CAPACITY, after_short=after)
    return expected


def compare(differences, sample, expected, **case):
    for key, value in expected.items():
        actual = sample.get(key)
        if actual != value:
            differences.append(dict(**case, field=key, expected=value, actual=actual))


def execute(args, work, report, evidence):
    compiler = args.compiler.resolve()
    home = work / "home"
    env = dict(confine(home), PWD=str(work), SIMPLEX_JOBS="2")
    options = dict(cwd=work, env=env)
    report["compiler"] = dict(sha256=digest(compiler))
    evidence.save(tool_sha256=report["compiler"]["sha256"])
    version = subprocess.check_output([compiler, "--version"], text=True, timeout=10, **options)
    report["compiler"]["version"] = version.strip()
    report["stage"] = "build"
    evidence.save(stage="build")
    shutil.copyfile(args.scene / "pipe" / "main.sx", work / "main.sx")
    report["source_sha256"] = digest(work / "main.sx")
    build = subprocess.run([compiler, "build", "main.sx", "-o", "probe", "--home", home],
                           capture_output=True, timeout=60, **options)
    report["build_exit"] = build.returncode
    build.check_returncode()
    probe = work / "probe"
    report["probe_sha256"] = digest(probe)
    report["stage"] = "run"
    evidence.save(stage="run")
    cases = [("echo", "default"), ("early", "default")]
    cases.extend((name, mode) for name in ("closed", "short") for mode in MODES)
    for name, mode in cases:
        sample = dict(name=name, mode=mode)
        report["observations"].append(sample)
        try:
            expected = trial([probe, name], mode, sample, **options)
            compare(report["differences"], sample, expected, name=name, mode=mode)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            report["differences"].append(dict(name=name, mode=mode, error=type(error).__name__,
                                              detail=str(error)[:500]))
        finally:
            reap(sample)
        compare(report["differences"], sample, dict(adopted=[]), name=name, mode=mode)
        if sample.get("exit") == FAULT:
            sample["write_error"] = "Fault.fault"
        elif sample.get("exit", 0) < 0:
            sample["signal"] = -sample["exit"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("work", type=Path)
    parser.add_argument("lane")
    parser.add_argument("scene", type=Path)
    parser.add_argument("compiler", type=Path)
    parser.add_argument("case", choices=["simplex-pipe"])
    parser.add_argument("evidence")
    args = parser.parse_args()
    host = os.uname()
    report = dict(case=args.case, lane=args.lane, host=f"{host.sysname} {host.machine}",
                  qualification_scope="standalone process.write diagnostic", stage="tool",
                  observations=[], differences=[], cleanup=False, passed=False)
    folder = None
    drained = False
    try:
        if (host.sysname, host.machine) != ("Linux", "x86_64"):
            raise ValueError("requires Linux x86_64")
        supervise()
        evidence = Evidence(args.evidence)
        with tempfile.TemporaryDirectory(dir=args.work.resolve(), prefix=args.case + "-") as folder:
            try:
                execute(args, Path(folder), report, evidence)
            finally:
                reap(report)
                drained = True
                compare(report["differences"], report, dict(adopted=[]))
    except Exception as error:
        failure = dict(stage=report["stage"], error=type(error).__name__, detail=str(error)[:500])
        if isinstance(error, subprocess.CalledProcessError):
            failure["stderr"] = (error.stderr or b"").decode(errors="replace")[-1500:]
        report["differences"].append(failure)
    report["cleanup"] = drained and folder is not None and not os.path.lexists(folder)
    if report["cleanup"] and not report["differences"]:
        evidence.save(stage="complete")
        report.update(stage="complete", passed=True)
    print(json.dumps(report, sort_keys=True), flush=True)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())

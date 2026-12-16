import subprocess
from pathlib import Path


def command(*args):
    return subprocess.check_output(args)


def run(lane, image, scene):
    expected = {"hello": (b"hello\n", 0o644), "inside/bin": (b"\0\xff\n\0", 0o755)}
    command("./probe", "pack")
    plain = command("gzip", "-dc", "local.tar.gz")
    Path("local.tar").write_bytes(plain)
    if command("tar", "-tf", "local.tar").decode().splitlines() != list(expected):
        raise ValueError("unexpected ustar paths")
    Path("received").mkdir()
    command("tar", "-xpf", "local.tar", "-C", "received")
    Path("inside").mkdir()
    for name, (data, mode) in expected.items():
        received = Path("received", name)
        if received.read_bytes() != data or received.stat().st_mode & 0o7777 != mode:
            raise ValueError(f"unexpected contents or mode for {name}")
        Path(name).write_bytes(data)
        Path(name).chmod(mode)
    command("tar", "--format=ustar", "-cf", "peer.tar", *expected)
    Path("peer.tar.gz").write_bytes(command("gzip", "-nc", "peer.tar"))
    command("tar", "--format=ustar", "--transform=s|hello|../bad|", "-cf", "invalid.tar", *expected)
    if not Path("invalid.tar").read_bytes().startswith(b"../bad\0"):
        raise ValueError("missing traversal fixture")
    command("./probe", "unpack")
    if [Path(name).read_bytes() for name in ("first", "second")] != [data for data, mode in expected.values()]:
        raise ValueError("Wenzi returned different file data")
    return dict(checks=["ustar-gzip-bidirectional", "paths", "modes", "bytes", "traversal-rejected"])

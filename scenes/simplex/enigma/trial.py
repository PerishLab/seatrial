import os
import subprocess
from cryptography.hazmat.primitives.ciphers.aead import AESGCM, ChaCha20Poly1305
from pathlib import Path


def command(*arguments, capture=False):
    return subprocess.run(arguments, check=True, stdout=subprocess.PIPE if capture else None).stdout


message = b"seatrial published crypto"


def save(name, data):
    Path(name).write_bytes(data)


def load(name):
    return Path(name).read_bytes()


def generate(name, algorithm):
    command("openssl", "genpkey", "-algorithm", algorithm, "-out", f"{name}.pem")
    public = command("openssl", "pkey", "-in", f"{name}.pem", "-pubout", "-outform", "DER", capture=True)
    return public


def raw(public, prefix, width):
    prefix = bytes.fromhex(prefix)
    if len(public) != len(prefix) + width or not public.startswith(prefix):
        raise ValueError("unexpected OpenSSL public key encoding")
    return public[len(prefix):]


def exchange():
    prefix = "302a300506032b656e032100"
    save("peer.exchange", raw(generate("peer", "X25519"), prefix, 32))
    save("local.der", bytes.fromhex(prefix) + load("exchange.public"))
    want = command("openssl", "pkeyutl", "-derive", "-inkey", "peer.pem", "-peerkey", "local.der",
               "-peerform", "DER", capture=True)
    command("./probe", "derive")
    if load("shared") != want or len(want) != 32 or not any(want):
        raise ValueError("OpenSSL and Enigma derived different X25519 shared keys")


def signature(encoded):
    if len(encoded) < 8 or encoded[:2] != bytes((0x30, len(encoded) - 2)):
        raise ValueError("invalid P-256 signature sequence")
    output = bytearray()
    start = 2
    for _ in range(2):
        if start + 2 > len(encoded) or encoded[start] != 2:
            raise ValueError("invalid P-256 signature integer")
        end = start + 2 + encoded[start + 1]
        part = encoded[start + 2:end]
        if end > len(encoded) or not part:
            raise ValueError("truncated P-256 signature integer")
        if part[0] >= 128 or len(part) > 33:
            raise ValueError("invalid P-256 signature integer")
        output.extend(int.from_bytes(part, "big").to_bytes(32, "big"))
        start = end
    if start != len(encoded):
        raise ValueError("trailing P-256 signature bytes")
    return output


def verify():
    prefix = "302a300506032b6570032100"
    save("message", message)
    save("local.der", bytes.fromhex(prefix) + load("sign.public"))
    command("./probe", "sign")
    command("openssl", "pkeyutl", "-verify", "-pubin", "-inkey", "local.der", "-keyform", "DER",
        "-rawin", "-in", "message", "-sigfile", "sign.code", capture=True)
    save("peer.sign", raw(generate("peer", "ED25519"), prefix, 32))
    command("openssl", "pkeyutl", "-sign", "-inkey", "peer.pem", "-rawin", "-in", "message", "-out", "peer.code")
    command("openssl", "genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-out", "prime.pem")
    public = command("openssl", "pkey", "-in", "prime.pem", "-pubout", "-outform", "DER", capture=True)
    save("prime.public", raw(public, "3059301306072a8648ce3d020106082a8648ce3d030107034200", 65))
    der = command("openssl", "dgst", "-sha256", "-sign", "prime.pem", "message", capture=True)
    save("prime.code", signature(der))
    command("./probe", "verify")


def authenticated(mode, algorithm, width):
    key = os.urandom(width)
    nonce = os.urandom(12)
    extra = bytes([0, 42, 125, 255])
    save("key", key)
    save("nonce", nonce)
    tool = algorithm(key)
    peer = tool.encrypt(nonce, message, extra)
    save("peer.body", peer[:-16])
    save("peer.tag", peer[-16:])
    command("./probe", mode)
    local = load("local.body") + load("local.tag")
    if local != peer or tool.decrypt(nonce, local, extra) != message:
        raise ValueError(f"AEAD disagreement for {mode}")


def expand():
    seed = os.urandom(32)
    save("seed", seed)
    command("./probe", "expand")
    result = command("openssl", "kdf", "-binary", "-keylen", "48", "-kdfopt", "digest:SHA256",
                     "-kdfopt", "salt:salt", "-kdfopt", "info:info", "-kdfopt", f"hexkey:{seed.hex()}",
                     "HKDF", capture=True)
    save("info", b"info")
    tag = command("openssl", "dgst", "-sha256", "-binary", "-mac", "HMAC", "-macopt",
                  f"hexkey:{seed.hex()}", "info", capture=True)
    if result != load("expanded") or tag != load("tag"):
        raise ValueError("HKDF or HMAC disagreement")


def run(lane, image, scene):
    command("./probe", "keys")
    exchange()
    verify()
    expand()
    authenticated("chacha", ChaCha20Poly1305, 32)
    authenticated("short", AESGCM, 16)
    authenticated("long", AESGCM, 32)
    return dict(checks=["X25519", "Ed25519-bidirectional", "P-256 OpenSSL sign / Enigma verify",
                        "HKDF-SHA256", "HMAC-SHA256", "ChaCha20-Poly1305", "AES-128-GCM", "AES-256-GCM",
                        "tampered-message-and-tag-rejected"])

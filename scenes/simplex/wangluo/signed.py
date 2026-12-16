import hashlib
import hmac
import re


def digest(data):
    return hashlib.sha256(data).hexdigest()


def mac(key, value):
    return hmac.digest(key, value.encode(), "sha256")


def verify(request, payload):
    stamp = request.headers.get("x-amz-date", "")
    pattern = r"AWS4-HMAC-SHA256 Credential=TRIAL/(\d{8})/us-east-1/s3/aws4_request, SignedHeaders=([a-z0-9;-]+), Signature=([0-9a-f]{64})"
    proof = re.fullmatch(pattern, request.headers.get("authorization", ""))
    if not proof or not re.fullmatch(r"\d{8}T\d{6}Z", stamp) or stamp[:8] != proof[1]:
        return False
    checksum = request.headers.get("x-amz-content-sha256")
    if checksum != digest(payload):
        return False
    names = proof[2].split(";")
    required = {"host", "x-amz-content-sha256", "x-amz-date"}
    if request.command == "PUT":
        required.add("if-none-match")
    if names != sorted(set(names)) or not required.issubset(names):
        return False
    if any(request.headers.get(name) is None for name in names):
        return False
    headers = "".join(name + ":" + " ".join(request.headers[name].split()) + "\n" for name in names)
    canonical = "\n".join([request.command, request.path, "", headers, proof[2], checksum])
    scope = f"{proof[1]}/us-east-1/s3/aws4_request"
    source = "\n".join(["AWS4-HMAC-SHA256", stamp, scope, digest(canonical.encode())])
    key = b"AWS4fixture"
    for part in scope.split("/"):
        key = mac(key, part)
    return hmac.compare_digest(mac(key, source).hex(), proof[3])

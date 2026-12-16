from dataclasses import dataclass
from http import HTTPStatus

import socket
import os
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import dns
import signed


def openssl(*arguments):
    subprocess.run(("openssl", *arguments), check=True, capture_output=True)


def authority():
    openssl("req", "-new", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
            "-nodes", "-keyout", "ca.key", "-out", "ca.pem", "-days", "2", "-subj", "/CN=Sea Trial Root",
            "-addext", "basicConstraints=critical,CA:TRUE", "-addext", "keyUsage=critical,keyCertSign,cRLSign")
    openssl("x509", "-in", "ca.pem", "-outform", "DER", "-out", "/trial/ca.der")


def certificate(name, hosts):
    openssl("req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
            "-nodes", "-subj", f"/CN={hosts[0]}", "-keyout", f"{name}.key", "-out", f"{name}.csr")
    domains = ",".join(f"DNS:{host}" for host in hosts)
    Path("leaf").write_text(f"subjectAltName={domains}\nbasicConstraints=critical,CA:FALSE\n"
                            "keyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth\n")
    issuer = ["-signkey", "unknown.key"] if name == "unknown" else ["-CA", "ca.pem", "-CAkey", "ca.key"]
    openssl("x509", "-req", "-in", f"{name}.csr", "-days", "1", "-extfile", "leaf", *issuer, "-out", f"{name}.pem")


@dataclass(frozen=True)
class Request:
    command: str
    path: str
    headers: dict[str, str]

    @classmethod
    def read(cls, source):
        command, path, protocol = line(source).split(" ")
        if protocol != "HTTP/1.1":
            raise ValueError("expected HTTP/1.1")
        headers = {}
        for _ in range(32):
            value = line(source)
            if not value:
                return cls(command, path, headers)
            name, content = value.split(":", 1)
            name = name.lower()
            if not name or name in headers:
                raise ValueError("invalid HTTP header")
            headers[name] = content.strip()
        raise ValueError("too many HTTP headers")


def line(source):
    value = source.readline(4097)
    if len(value) > 4096 or not value.endswith(b"\r\n"):
        raise ValueError("invalid HTTP line")
    return value[:-2].decode("ascii")


def response(stream, status, headers):
    start = f"HTTP/1.1 {status} {HTTPStatus(status).phrase}\r\n"
    fields = "".join(f"{name}: {value}\r\n" for name, value in headers.items())
    stream.sendall((start + fields + "\r\n").encode("ascii"))


class Exchange:
    def __init__(self, stream, source, request):
        self.stream = stream
        self.source = source
        self.request = request

    def reply(self, status, body=b""):
        response(self.stream, status, {"Content-Length": len(body)})
        if self.request.command != "HEAD":
            self.stream.sendall(body)

    def echo(self):
        if self.request.headers.get("content-length") != "7":
            return self.reply(400)
        self.reply(200, self.source.read(7))

    def events(self):
        response(self.stream, 200, {"Content-Type": "text/event-stream", "Transfer-Encoding": "chunked"})
        for part in [b"event: update\ndata: first\n", b"data: second\n\n", b"data: third\n\n", b"data: [DONE]\n\n"]:
            self.stream.sendall(f"{len(part):x}\r\n".encode() + part + b"\r\n")
            time.sleep(0.025)
        self.stream.sendall(b"0\r\n\r\n")

    def wait(self):
        time.sleep(2)
        self.reply(200, b"late")


class Peer:
    def __init__(self, port, name, host):
        self.host = host
        self.lock = threading.Lock()
        self.data = None
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.minimum_version = ssl.TLSVersion.TLSv1_3
        self.context.maximum_version = ssl.TLSVersion.TLSv1_3
        self.context.set_alpn_protocols(["http/1.1"])
        self.context.load_cert_chain(f"{name}.pem", f"{name}.key")
        self.socket = socket.create_server(("", port))

    def listen(self):
        while True:
            stream, _ = self.socket.accept()
            threading.Thread(target=self.accept, args=(stream,), daemon=True).start()

    def accept(self, stream):
        with stream:
            stream.settimeout(5)
            try:
                self.exchange(stream)
            except ssl.SSLError as error:
                print(f"TLS {error.reason}", flush=True)
            except (OSError, ValueError):
                return

    def exchange(self, stream):
        with self.context.wrap_socket(stream, server_side=True) as secure, secure.makefile("rb") as source:
            if secure.selected_alpn_protocol() != "http/1.1":
                raise ValueError("ALPN mismatch")
            while True:
                self.route(Exchange(secure, source, Request.read(source)))

    def route(self, exchange):
        request = exchange.request
        print(f"request {request.command} {request.path}", flush=True)
        routes = {
            ("GET", "/health"): lambda: exchange.reply(200, b"wangluo"),
            ("POST", "/echo"): exchange.echo,
            ("GET", "/events"): exchange.events,
            ("GET", "/wait"): exchange.wait,
            ("GET", "/trial/case"): lambda: self.object(exchange),
            ("PUT", "/trial/case"): lambda: self.put(exchange),
        }
        routes.get((request.command, request.path), lambda: exchange.reply(404))()

    def object(self, exchange):
        request = exchange.request
        if request.headers.get("host") != self.host or not signed.verify(request, b""):
            return exchange.reply(403)
        with self.lock:
            data = self.data
        exchange.reply(404) if data is None else exchange.reply(200, data)

    def put(self, exchange):
        request = exchange.request
        length = int(request.headers.get("content-length", "-1"))
        if request.headers.get("host") != self.host or not 0 <= length <= 64:
            return exchange.reply(400)
        body = exchange.source.read(length)
        if len(body) != length:
            return exchange.reply(400)
        if not signed.verify(request, body) or request.headers.get("if-none-match") != "*":
            return exchange.reply(403)
        with self.lock:
            if self.data is not None:
                return exchange.reply(412)
            self.data = body
        exchange.reply(200)


def run(api, objects):
    with tempfile.TemporaryDirectory() as folder:
        os.chdir(folder)
        authority()
        certificate("good", (api, objects))
        certificate("wrong", ("wrong.internal",))
        certificate("unknown", (api,))
        peers = [Peer(8080, "good", objects), Peer(8443, "wrong", objects), Peer(9443, "unknown", objects)]
        listeners = [peer.listen for peer in peers]
        listeners.extend(server.serve_forever for server in dns.servers((api.encode(), objects.encode())))
        for listen in listeners:
            threading.Thread(target=listen, daemon=True).start()
        print("READY", flush=True)
        threading.Event().wait()


run(*sys.argv[1:])

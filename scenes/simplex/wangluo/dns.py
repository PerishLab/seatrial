import socket
import socketserver
import struct
import time


def response(query, host, names, truncate):
    if len(query) < 17 or query[4:12] != b"\x00\x01\x00\x00\x00\x00\x00\x00":
        return None
    start = 12
    labels = []
    while start < len(query) and query[start]:
        size = query[start]
        if size > 63 or start + size + 1 >= len(query):
            return None
        labels.append(query[start + 1:start + 1 + size])
        start += size + 1
    end = start + 5
    if end != len(query):
        return None
    name = b".".join(labels)
    known = name in names
    record = query[start + 1:end] == b"\x00\x01\x00\x01"
    answer = known and record
    retry = answer and truncate and name.startswith(b"s3.")
    if retry:
        print("DNS truncated", name.decode(), time.monotonic_ns(), flush=True)
    count = int(known and record and not retry)
    flags = 0x8500 | (0x0200 if retry else 0) | (0 if known else 3)
    prefix = query[:2] + struct.pack("!HHHHH", flags, 1, count, 0, 0) + query[12:end]
    if not count:
        return prefix
    print("DNS", "udp" if truncate else "tcp", name.decode(), time.monotonic_ns(), flush=True)
    return prefix + struct.pack("!HHHIH", 0xc00c, 1, 1, 0, 4) + socket.inet_aton(host)


class Packet(socketserver.BaseRequestHandler):
    def handle(self):
        data, handle = self.request
        answer = self.server.answer(data, True)
        if answer:
            handle.sendto(answer, self.client_address)


class Stream(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(2)
        size = self.rfile.read(2)
        if len(size) != 2:
            return
        answer = self.server.answer(self.rfile.read(int.from_bytes(size, "big")), False)
        if answer:
            self.wfile.write(len(answer).to_bytes(2, "big") + answer)


def servers(names):
    host = socket.gethostbyname(socket.gethostname())
    datagram = socketserver.ThreadingUDPServer(("", 53), Packet)
    stream = socketserver.ThreadingTCPServer(("", 53), Stream)
    for server in (datagram, stream):
        server.answer = lambda query, truncate: response(query, host, names, truncate)
        server.daemon_threads = True
    return datagram, stream

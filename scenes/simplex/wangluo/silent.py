import socket
import time

with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as server:
    server.bind(("", 53))
    print("READY", flush=True)
    while True:
        query, address = server.recvfrom(4096)
        print("silent", query[12:].hex(), time.monotonic_ns(), flush=True)

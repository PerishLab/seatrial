import json
import struct


MAGIC = b"\x8e"
FALLBACK = MAGIC + b"\x7f"
FRAME = 8_388_608
REQUEST = 131_072
KEYS = [
    "Up", "Down", "Left", "Right", "Home", "End", "Insert", "Delete",
    "Previous", "Next", "Enter", "Tabulate", "Backspace", "Backtab", "Escape",
]


def need(ok):
    if not ok:
        raise ValueError("invalid Wire 14 payload")


def choice(tag, names):
    need(tag < len(names))
    return names[tag]


def flags(mask, *names):
    return {name: bool(mask & (1 << bit)) for bit, name in enumerate(names)}


class Reader:
    def __init__(self, data):
        self.data = data
        self.pos = 0

    def left(self):
        return len(self.data) - self.pos

    def take(self, count):
        need(count <= self.left())
        start = self.pos
        self.pos += count
        return self.data[start:self.pos]

    def byte(self):
        return self.take(1)[0]

    def num(self, fmt):
        return struct.unpack(fmt, self.take(struct.calcsize(fmt)))[0]

    def mask(self, bits):
        mask = self.byte()
        need(mask < 1 << bits)
        return mask

    def text(self, limit=FRAME):
        size = self.num("!I")
        need(size <= limit)
        return self.take(size).decode("utf-8")

    def ident(self):
        value = self.num("!Q")
        need(value != 0)
        return value

    def pair(self, x, y):
        return {x: self.num("!H"), y: self.num("!H")}

    def bits(self, count):
        value = int.from_bytes(self.take((count + 7) // 8), "little")
        need(value >> count == 0)
        return [bool(value & (1 << bit)) for bit in range(count)]

    def fault(self):
        return {"code": self.text(), "message": self.text()}

    def cursor(self):
        return {"position": self.pair("x", "y"), **flags(self.mask(2), "visible", "pending")}

    def modes(self):
        return {
            "keyboard": self.byte(),
            **flags(self.mask(4), "cursor", "keypad", "paste", "alternate"),
            "tracking": choice(self.byte(), ["Off", "Press", "Button", "Drag", "Motion"]),
            "encoding": choice(self.byte(), ("Legacy", "Utf8", "Sgr")),
        }

    def color(self):
        tag = self.byte()
        if tag == 1:
            return {"Indexed": self.byte()}
        need(tag == 2)
        return {"Rgb": list(self.take(3))}

    def brush(self, mask):
        link = self.byte() if mask & 32 else None
        need(link != 0)
        style = {
            **flags(mask, "bold", "dim", "italic", "underline", "inverse"),
            "foreground": self.color() if mask & 64 else "Default",
            "background": self.color() if mask & 128 else "Default",
        }
        return {"style": style, "link": link}

    def cells(self, count):
        need(count <= self.left() * 126)
        brush = self.brush(0)
        cells = []
        while len(cells) < count:
            tag = self.byte()
            if tag == 255:
                brush = self.brush(self.byte())
                tag = self.byte()
            if 0x81 <= tag <= 0xfe:
                cells.extend({"text": "", "width": 1, **brush} for _ in range(tag & 127))
            elif 0x41 <= tag <= 0x7f:
                cells.extend({"text": char, "width": 1, **brush} for char in self.take(tag & 63).decode("ascii"))
            elif 0x21 <= tag <= 0x36:
                cells.append({"text": self.take(tag - 32).decode("utf-8"), "width": 2, **brush})
                cells.append({"text": "", "width": 0, **brush})
            else:
                need(tag == 1)
                width = self.byte()
                size = self.byte()
                need(size <= 22)
                cells.append({"text": self.take(size).decode("utf-8"), "width": width, **brush})
            need(len(cells) <= count)
        return cells

    def screen(self, patch=False):
        state = {key: self.num("!Q") for key in ("bytes", "unsupported", "bells")}
        if patch:
            state["base"] = self.num("!Q")
        state["revision"] = self.num("!Q")
        need(not patch or state["revision"] > state["base"])
        extent = self.pair("width", "height")
        width, height = extent["width"], extent["height"]
        need(0 < width <= 512 and 0 < height <= 256)
        state.update(extent=extent, cursor=self.cursor(), modes=self.modes(), wrapped=self.bits(height))
        count = self.num("!H")
        if patch:
            state["rows"] = self.rows(count, width, height)
        else:
            need(count <= 255 and count * 4 <= self.left())
            state["links"] = [self.text() for _ in range(count)]
            state["cells"] = self.cells(width * height)
        return state

    def rows(self, count, width, height):
        need(count * 6 <= self.left())
        rows = []
        budget = width * height
        for _ in range(count):
            row, start, length = struct.unpack("!HHH", self.take(6))
            need(row < height and start + length <= width and length <= budget)
            budget -= length
            rows.append({"row": row, "start": start, "cells": self.cells(length)})
        return rows

    def scope(self):
        return {"host": list(self.take(16)), "pane": self.ident(), "epoch": self.num("!Q")}

    def history(self):
        return {
            "ticket": self.num("!Q"), "scope": self.scope(), "first": self.num("!Q"),
            "next": self.num("!Q"), "top": self.num("!Q"), "column": self.num("!H"),
            "bytes": self.num("!Q"), "evicted": self.num("!Q"), "screen": self.screen(),
        }

    def process(self):
        pane = self.ident()
        mask = self.mask(7)
        return {
            "pane": pane, **flags(mask, "io", "closing", "exited", "eof"),
            "code": self.num("!i") if mask & 16 else None,
            "signal": self.num("!i") if mask & 32 else None,
            "fault": self.fault() if mask & 64 else None,
        }

    def finished(self):
        ident = self.num("!Q")
        result = {"Err": self.fault()} if self.mask(1) else {"Ok": None}
        return {"request": ident, "result": result}

    def read(self):
        ticket = self.num("!Q")
        back, column = struct.unpack("!HH", self.take(4))
        mask = self.mask(2)
        scope = self.scope() if mask & 1 else None
        top = self.num("!Q") if mask & 2 else None
        return dict(ticket=ticket, back=back, column=column, scope=scope, top=top)

    def mods(self):
        return flags(self.mask(3), "shift", "alt", "control")

    def key(self):
        code = self.byte()
        if code < len(KEYS):
            return KEYS[code]
        if code in (15, 17):
            value = chr(self.num("!I"))
            need(not 0xd800 <= ord(value) <= 0xdfff)
            return {"Alt" if code == 15 else "Control": value}
        if code == 16:
            return {"Function": self.byte()}
        need(code == 18)
        return {"Modified": {"code": self.num("!I"), "modifiers": self.mods()}}

    def mouse(self):
        position = self.pair("x", "y")
        modifiers = self.mods()
        tag = self.byte()
        if tag in (0, 1, 3):
            name = {0: "Press", 1: "Release", 3: "Move"}[tag]
            action = {name: choice(self.byte(), ("Left", "Middle", "Right"))}
        elif tag == 2:
            action = {"Move": None}
        else:
            need(tag in (4, 5))
            action = {"Wheel": "Up" if tag == 4 else "Down"}
        return dict(position=position, modifiers=modifiers, action=action)

    def input(self):
        tag = self.byte()
        if tag in (0, 1):
            return {("Text", "Paste")[tag]: self.text(REQUEST)}
        if tag == 2:
            return {"Key": self.key()}
        need(tag == 3)
        return {"Mouse": self.mouse()}


def unpack(payload, limit, decode):
    need(0 < len(payload) <= limit)
    if payload.startswith(MAGIC) and not payload.startswith(FALLBACK):
        reader = Reader(payload[1:])
        value = decode(reader, reader.byte())
        need(reader.left() == 0)
    else:
        value = json.loads(payload[2:] if payload.startswith(FALLBACK) else payload)
        need(isinstance(value, dict))
    return value


def resize(reader):
    session = reader.ident()
    geometry = reader.pair("columns", "rows")
    need(all(geometry.values()))
    return {"Workspace": {"Resize": dict(session=session, geometry=geometry)}}


MESSAGES = {
    1: lambda r: {"Patch": {"pane": r.ident(), "state": r.screen(patch=True)}},
    2: lambda r: {"Screen": {"pane": r.ident(), "state": r.screen()}},
    3: lambda r: {"History": {"request": r.num("!Q"), "state": r.history()}},
    4: lambda r: {"Process": r.process()},
    5: lambda r: {"Finished": r.finished()},
    6: lambda r: {"Lifecycle": choice(r.byte(), ("Quiescing", "Restarting", "Handoff"))},
}


COMMANDS = {
    1: lambda r: {"Send": {"pane": r.ident(), "input": r.input()}},
    2: lambda r: {"History": {"pane": r.ident(), "read": r.read()}},
    3: resize,
    4: lambda r: {"Inspect": r.ident()},
    5: lambda r: {"Describe": r.ident()},
    6: lambda _: "Capabilities",
    7: lambda _: "Status",
    8: lambda _: "Shutdown",
}


def reply(reader, tag):
    need(tag in MESSAGES)
    return MESSAGES[tag](reader)


def message(payload: bytes) -> dict:
    return unpack(payload, FRAME, reply)


def call(reader, tag):
    need(tag in COMMANDS)
    version, ident = struct.unpack("!HQ", reader.take(10))
    return dict(version=version, id=ident, command=COMMANDS[tag](reader))


def request(payload: bytes) -> dict:
    value = unpack(payload, REQUEST, call)
    need(value.get("version") == 14)
    return value

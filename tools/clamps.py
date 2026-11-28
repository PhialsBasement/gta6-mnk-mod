"""Widen GTA VI's 236 inlined +-1 action clamps to +-64 and scale the look actions.

Each clamp loads 1.0 / -1.0 from read-only data right after `value * action scale`;
the patches repoint those loads at 64.0 / -64.0 (4-byte rip-relative fields, list in
clamp_patches.json, made from the PS5 eboot in IDA). The look actions' scale floats
(+0x40) are set so their values can exceed 1.

Usage: clamps.py apply [look_scale]   |   clamps.py revert
"""
import os
import json
import socket
import struct
import sys

PS5, PORT = os.environ.get("PS5_HOST", "192.168.137.217"), 9890
PATCHES = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "data", "gta_clamp_patches.json")
SAVED_SCALES = os.path.join(os.path.dirname(os.path.realpath(__file__)), "look_scales.json")
BASE = 0x400000                      # GTA's eboot base on this console (ps5repl `base`)
ACTION_TABLE_OFFSET = 0xD7B30EC
ACTION_SIZE, ACTION_ID_AT = 0x160, 0x128
ACTION_SCALE_AT = 0xD0 + 0x40      # value object at +0xD0, its scale float at +0x40
LOOK_ACTIONS = {390: 0xA987235F, 637: 0xD2047988}   # INPUT_LOOK_LR, INPUT_LOOK_UD
DEFAULT_LOOK_SCALE = 4.0


class Repl:
    def __init__(self):
        self.s = socket.create_connection((PS5, PORT), timeout=10)
        self.reply()

    def reply(self):
        buf = b""
        while not buf.endswith(b"> "):
            chunk = self.s.recv(65536)
            if not chunk:
                raise ConnectionError("ps5repl closed the connection")
            buf += chunk
        return buf[:-2].decode(errors="replace").strip()

    def cmd(self, line):
        self.s.sendall(line.encode() + b"\n")
        return self.reply()

    def read(self, addr, n):
        text = self.cmd("read %x %x" % (addr, n))
        raw = b""
        for line in text.splitlines()[1:]:
            raw += bytes.fromhex("".join(line.split(":", 1)[1].split("  ")[0].split()))
        if len(raw) != n:
            raise RuntimeError(text)
        return raw

    def write(self, addr, data):
        text = self.cmd("write %x %s" % (addr, data.hex()))
        if "(verified)" not in text:
            raise RuntimeError(text)


def look_scale_addrs(repl):
    table = repl.read(BASE + ACTION_TABLE_OFFSET, 12)
    count, array = struct.unpack("<IQ", table)
    if count != 699:
        raise RuntimeError("action table not found (count %d)" % count)
    out = {}
    for index, ident in LOOK_ACTIONS.items():
        action = array + index * ACTION_SIZE
        if struct.unpack("<I", repl.read(action + ACTION_ID_AT, 4))[0] != ident:
            raise RuntimeError("action %d is not the look action we expect" % index)
        out[index] = action + ACTION_SCALE_AT
    return out


def patch_all(repl, use_new):
    patches = json.load(open(PATCHES))["patches"]
    want_from, want_to = ("old", "new") if use_new else ("new", "old")
    done = skipped = 0
    for p in patches:
        addr = BASE + int(p["addr"], 16)
        cur = repl.read(addr, 4).hex()
        if cur == p[want_to]:
            skipped += 1
            continue
        if cur != p[want_from]:
            raise RuntimeError("bytes at %x are %s, expected %s: stopping" % (addr, cur, p[want_from]))
        repl.write(addr, bytes.fromhex(p[want_to]))
        done += 1
    print("%s %d clamp patches (%d already in place)" % ("applied" if use_new else "reverted", done, skipped))


def apply(look_scale):
    repl = Repl()
    addrs = look_scale_addrs(repl)
    saved = {i: struct.unpack("<f", repl.read(a, 4))[0] for i, a in addrs.items()}
    try:
        json.load(open(SAVED_SCALES))       # keep the very first originals
    except (OSError, ValueError):
        json.dump(saved, open(SAVED_SCALES, "w"))
    patch_all(repl, True)
    for index, addr in addrs.items():
        repl.write(addr, struct.pack("<f", look_scale))
        print("look action %d scale %.3f -> %.3f" % (index, saved[index], look_scale))


def revert():
    repl = Repl()
    addrs = look_scale_addrs(repl)
    originals = json.load(open(SAVED_SCALES))
    for index, addr in addrs.items():
        repl.write(addr, struct.pack("<f", originals[str(index)]))
        print("look action %d scale restored to %.3f" % (index, originals[str(index)]))
    patch_all(repl, False)


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "apply":
        apply(float(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_LOOK_SCALE)
    elif len(sys.argv) == 2 and sys.argv[1] == "revert":
        revert()
    else:
        print(__doc__)

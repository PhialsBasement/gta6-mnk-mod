"""Enables Max Criminal Profile, then snapshots its hook, the cave padding and the
main-loop pointer every POLL_S until the game dies, printing every byte that changes."""
import os
import struct
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "mouse-pad"))
import gta_cheats
from gta_gamestate import Repl

BASE = 0x400000
POLL_S = 0.1
RUN_S = 30
CHUNK = 0x1000                                  # ps5repl read limit
# 4 KB pages whose physical frame is tracked: the hook page and the three cave pages.
PHYS_PAGES = [0x4495000, 0x8F69000, 0x8F6A000, 0x8F6B000]
REGIONS = {
    "main-loop fn 4495F80": (0x4495F80, 0x18),
    "off_AAEA720 (loop ptr)": (0xAAEA720, 8),
    "cave padding 8F69000": (0x8F69000, 0x3000),
}


def snapshot(repl):
    snap = {}
    for name, (off, size) in REGIONS.items():
        data = b""
        for at in range(0, size, CHUNK):
            data += repl.read(BASE + off + at, min(CHUNK, size - at))
        snap[name] = data
    for off in PHYS_PAGES:
        snap["phys %x" % off] = repl.command("phys %x" % (BASE + off)).strip().encode()
    return snap


def report_changes(old, new, elapsed_s):
    for off in PHYS_PAGES:
        key = "phys %x" % off
        if old[key] != new[key]:
            print("  %.1fs PHYS FRAME of page %x: %s -> %s" % (elapsed_s, off, old[key].decode(), new[key].decode()))
    for name, (off, _) in REGIONS.items():
        a, b = old[name], new[name]
        i = 0
        while i < len(a):
            if a[i] == b[i]:
                i += 1
                continue
            j = i
            while j < len(a) and a[j] != b[j]:
                j += 1
            print("  %.1fs CHANGED %s @ %x (+%d bytes): %s -> %s"
                  % (elapsed_s, name, off + i, j - i, a[i:j][:32].hex(), b[i:j][:32].hex()))
            i = j


CAVE = 0x8F6A600
TIER_CALL = 0x8F6A73F          # call 0x1642630 inside the cave
TIER_FN = 0x1642630
STUB = 0x8F6A7C0               # free padding right after the cave (ends 0x8F6A7A9)
MINUS_ONE_F32 = 0xBF800000


def rel32(src_next, dst):
    return struct.pack("<i", dst - src_next)


def tier_read_variant(entries):
    """Same cheat, but the cave's tier call goes through a stub setting xmm0 = -1.0."""
    out = []
    for e in entries:
        if int(e["offset"], 16) != CAVE:
            out.append(e)
            continue
        code = bytearray(bytes.fromhex(e["on"]))
        at = TIER_CALL - CAVE
        assert code[at] == 0xE8 and code[at + 1:at + 5] == rel32(TIER_CALL + 5, TIER_FN)
        code[at + 1:at + 5] = rel32(TIER_CALL + 5, STUB)
        pad = bytes(STUB - CAVE - len(code))
        stub = (b"\xb8" + struct.pack("<I", MINUS_ONE_F32)      # mov eax, -1.0f
                + bytes.fromhex("c5f96ec0")                        # vmovd xmm0, eax
                + b"\xe9" + rel32(STUB + 14, TIER_FN))            # jmp 0x1642630
        on = bytes(code) + pad + stub
        out.append({"offset": e["offset"], "on": on.hex(), "off": "00" * len(on)})
    return out


def main():
    repl = Repl()
    name, entries = gta_cheats.load_cheats()[5]
    assert name == "Max Criminal Profile", name
    if "--tier-read" in sys.argv:
        entries = tier_read_variant(entries)
        print("EXPERIMENT: sub_1642630 called with xmm0 = -1.0 (read tier, no stat write)")
    print("state:", repl.command("state"), "| on:", gta_cheats.is_on(repl, entries))
    gta_cheats.set_cheat(repl, entries, True)
    start = time.time()
    last = snapshot(repl)
    print("ON. loop ptr = %x" % int.from_bytes(last["off_AAEA720 (loop ptr)"], "little"))
    print("frames:", ", ".join("%x=%s" % (off, last["phys %x" % off].decode()) for off in PHYS_PAGES))
    while time.time() - start < RUN_S:
        time.sleep(POLL_S)
        elapsed_s = time.time() - start
        try:
            cur = snapshot(repl)
        except Exception as err:
            print("  %.1fs game gone: %s | state: %s" % (elapsed_s, err, repl.command("state")))
            return
        report_changes(last, cur, elapsed_s)
        last = cur
    print("survived %ds, state: %s" % (RUN_S, repl.command("state")))


main()

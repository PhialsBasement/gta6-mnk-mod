"""Toggles every cheat on and off through gta_cheats (awrite for hooks), then compares
every 16 KB code page a cheat touches with eboot.bin. Each differing byte must belong to
a cheat entry or a look-patch field; anything else is reported as UNEXPECTED."""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "mouse-pad"))
import gta_cheats
import gta_patches
from gta_gamestate import Repl

BASE = 0x400000
EBOOT = "/mnt/models/re/gta6-ps5/eboot.bin"
TEXT_FILE_OFFSET = 0x4000       # PT_LOAD 0: vaddr 0 at file offset 0x4000
TEXT_FILESZ = 0x8F692DC         # bytes past this in the segment's last page load as zero
PAGE = 0x4000
READ_MAX = 0x1000
ON_S, OFF_S = 3.0, 2.0


def alive(repl):
    reply = repl.command("state")
    if not reply.startswith("ok"):
        raise SystemExit("GAME DOWN: %s" % reply)
    return reply


def toggle_all(repl):
    for name, entries in gta_cheats.load_cheats():
        gta_cheats.set_cheat(repl, entries, True)
        assert gta_cheats.is_on(repl, entries), name
        time.sleep(ON_S)
        on_state = alive(repl)
        gta_cheats.set_cheat(repl, entries, False)
        assert not gta_cheats.is_on(repl, entries), name
        time.sleep(OFF_S)
        print("  %-22s on %.0fs (%s), off %.0fs (%s)" % (name, ON_S, on_state, OFF_S, alive(repl)))


def expected_ranges():
    ranges = []
    for name, entries in gta_cheats.load_cheats():
        for e in entries:
            start = int(e["offset"], 16)
            ranges.append((start, start + len(bytes.fromhex(e["on"])), "cheat " + name))
    for p in gta_patches._patches():
        start = int(p["addr"], 16)
        ranges.append((start, start + 4, "look patch"))
    return ranges


def file_bytes(eboot, off, n):
    out = bytearray(n)
    have = max(0, min(n, TEXT_FILESZ - off))
    eboot.seek(TEXT_FILE_OFFSET + off)
    out[:have] = eboot.read(have)
    return bytes(out)


def live_bytes(repl, off, n):
    data = b""
    while len(data) < n:
        data += repl.read(BASE + off + len(data), min(READ_MAX, n - len(data)))
    return data


def check_pages(repl):
    ranges = expected_ranges()
    pages = sorted({start & ~(PAGE - 1) for start, _, label in ranges if label.startswith("cheat")})
    unexpected, explained = [], 0
    with open(EBOOT, "rb") as eboot:
        for page in pages:
            want, live = file_bytes(eboot, page, PAGE), live_bytes(repl, page, PAGE)
            for i in range(PAGE):
                if want[i] == live[i]:
                    continue
                at = page + i
                if any(lo <= at < hi for lo, hi, _ in ranges):
                    explained += 1
                    continue
                unexpected.append((at, want[i], live[i]))
    print("pages checked: %d (%d KB) | differing bytes explained by cheats/patches: %d | UNEXPECTED: %d"
          % (len(pages), len(pages) * PAGE // 1024, explained, len(unexpected)))
    for at, w, l in unexpected[:20]:
        print("  UNEXPECTED %x: file %02x live %02x" % (at, w, l))


def main():
    repl = Repl()
    print("game:", alive(repl))
    print("toggling every cheat on and off:")
    toggle_all(repl)
    check_pages(repl)


main()

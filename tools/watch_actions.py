"""Read-only: prints GTA VI input actions whenever their active flag, value or source changes.

Use it to find which pad button drives an action: get into the right context (e.g. a
plane), press buttons one at a time, and see which press moves the action.

Usage: watch_actions.py [seconds] [INPUT_NAME ...]
"""
import os
import struct
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "mouse-pad"))
from gta_gamestate import Repl  # noqa: E402

BASE = 0x400000
ACTION_TABLE = 0xD7B30EC        # u32 count, u64 array
ACTION_SIZE = 0x160
ACTION_VALUE = 0xD4             # u32 entry count, u64 -> {u32 source, float value}
ACTION_HASH = 0x128
ACTION_FLAGS = 0x158
ACTIVE_BIT = 2
NO_SOURCE = 0x00F000FF
POLL_S = 0.02
DEFAULT_ACTIONS = ["INPUT_VEH_FLY_ATTACK", "INPUT_VEH_FLY_THROTTLE_UP", "INPUT_VEH_ATTACK",
                   "INPUT_VEH_ACCELERATE"]


def joaat(name):
    """RAGE one-at-a-time hash of the lowercased name (how the action table is keyed)."""
    h = 0
    for c in name.lower().encode():
        h = (h + c) & 0xFFFFFFFF
        h = (h + (h << 10)) & 0xFFFFFFFF
        h ^= h >> 6
    h = (h + (h << 3)) & 0xFFFFFFFF
    h ^= h >> 11
    return (h + (h << 15)) & 0xFFFFFFFF


def action_addresses(repl, names):
    count, array = struct.unpack("<IQ", repl.read(BASE + ACTION_TABLE, 12))
    by_hash = {}
    for i in range(count):
        by_hash[struct.unpack("<I", repl.read(array + i * ACTION_SIZE + ACTION_HASH, 4))[0]] = i
    out = {}
    for name in names:
        index = by_hash.get(joaat(name))
        if index is None:
            print("not in the action table:", name)
            continue
        out[name] = array + index * ACTION_SIZE
    return out


def read_action(repl, addr):
    flags = struct.unpack("<I", repl.read(addr + ACTION_FLAGS, 4))[0]
    count, entries = struct.unpack("<IQ", repl.read(addr + ACTION_VALUE, 12))
    source, value = struct.unpack("<If", repl.read(entries, 8)) if count else (NO_SOURCE, 0.0)
    return bool(flags & ACTIVE_BIT), round(value, 3), source


def main():
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 60.0
    names = sys.argv[2:] or DEFAULT_ACTIONS
    repl = Repl()
    actions = action_addresses(repl, names)
    last = {}
    end = time.monotonic() + seconds
    print("watching for %gs: %s" % (seconds, ", ".join(actions)), flush=True)
    while time.monotonic() < end:
        for name, addr in actions.items():
            now = read_action(repl, addr)
            if last.get(name) == now:
                continue
            last[name] = now
            active, value, source = now
            print("%7.2fs %-28s active %d value %6.3f source %s" % (
                seconds - (end - time.monotonic()), name, active, value,
                "none" if source == NO_SOURCE else "%08x" % source), flush=True)
        time.sleep(POLL_S)


if __name__ == "__main__":
    main()

"""GTA VI (PPSA38500 v01.002.001) look patches, applied through ps5repl.

The game clamps every analog action value to +-1 in 236 inlined copies of its action
getter, each loading 1.0 / -1.0 from read-only data right after `value * action scale`.
The patches repoint those loads at 64.0 / -64.0 (4-byte rip-relative fields, made from
the PS5 eboot in IDA), and the look actions' scale is raised so their values can pass 1:
the camera then turns faster than its old full-stick limit.

Memory only: a game restart undoes them. Usage: gta_patches.py apply [scale] | revert
"""
import json
import os
import struct
import sys

# Project data dir; realpath because ~/.local/bin holds symlinks to these scripts.
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "data")
PATCH_FILE = os.path.join(DATA_DIR, "gta_clamp_patches.json")
BASE = 0x400000                       # GTA's eboot base (ps5repl `base`)
ACTION_TABLE_OFFSET = 0xD7B30EC
ACTION_COUNT = 699
ACTION_SIZE = 0x160
ACTION_ID_AT = 0x128
ACTION_SCALE_AT = 0xD0 + 0x40         # value object at +0xD0, its scale float at +0x40
STOCK_SCALE = 1.0
LOOK_ACTIONS = {390: 0xA987235F, 637: 0xD2047988}   # INPUT_LOOK_LR, INPUT_LOOK_UD
DEFAULT_LOOK_SCALE = 3.0


def _patches():
    with open(PATCH_FILE) as f:
        return json.load(f)["patches"]


def look_scale_addrs(repl):
    count, array = struct.unpack("<IQ", repl.read(BASE + ACTION_TABLE_OFFSET, 12))
    if count != ACTION_COUNT:
        raise RuntimeError("action table not ready (count %d)" % count)
    out = []
    for index, ident in LOOK_ACTIONS.items():
        action = array + index * ACTION_SIZE
        if struct.unpack("<I", repl.read(action + ACTION_ID_AT, 4))[0] != ident:
            raise RuntimeError("action %d is not the look action we expect" % index)
        out.append(action + ACTION_SCALE_AT)
    return out


def _set_clamps(repl, patched):
    """Puts every clamp field in the wanted state; returns how many were changed."""
    have, want = ("old", "new") if patched else ("new", "old")
    changed = 0
    for p in _patches():
        addr = BASE + int(p["addr"], 16)
        cur = repl.read(addr, 4).hex()
        if cur == p[want]:
            continue
        if cur != p[have]:
            raise RuntimeError("unexpected bytes %s at %x: wrong game version?" % (cur, addr))
        repl.write(addr, bytes.fromhex(p[want]))
        changed += 1
    return changed


def _set_scale(repl, scale):
    for addr in look_scale_addrs(repl):
        repl.write(addr, struct.pack("<f", scale))


def apply(repl, scale):
    changed = _set_clamps(repl, True)
    _set_scale(repl, scale)
    return changed


def revert(repl):
    _set_scale(repl, STOCK_SCALE)
    return _set_clamps(repl, False)


def is_applied(repl, scale):
    """Cheap check (two small reads): first clamp field patched and look scale set."""
    first = _patches()[0]
    if repl.read(BASE + int(first["addr"], 16), 4).hex() != first["new"]:
        return False
    addr = look_scale_addrs(repl)[0]
    return abs(struct.unpack("<f", repl.read(addr, 4))[0] - scale) < 1e-6


def main():
    from gta_gamestate import Repl
    if len(sys.argv) >= 2 and sys.argv[1] == "apply":
        scale = float(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_LOOK_SCALE
        print("applied: %d clamp fields changed, look scale %.2f" % (apply(Repl(), scale), scale))
    elif len(sys.argv) == 2 and sys.argv[1] == "revert":
        print("reverted: %d clamp fields restored, look scale %.2f" % (revert(Repl()), STOCK_SCALE))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()

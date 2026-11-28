#!/usr/bin/env python3
"""Read-only probe of the GTA VI (PPSA38500 v01.002.001) look pipeline through ps5repl.

Prints, every game frame (30 fps), the values the camera look path works with, so the
open questions in input_pipeline.md can be settled by moving the mouse while it runs:
pad stick floats, LOOK action values, each look-input behaviour's outputs, and the
camera blackboard (V, MAG, S, accel/decel, speed fractions, per-frame rotation delta).

Only `read` commands are sent. Usage: python3 -I probe_look.py [seconds]
"""
import os
import struct
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "mouse-pad"))
from gta_gamestate import Repl  # noqa: E402

BASE = 0x400000
PAD_SLOT0 = 0xE063630            # first pad slot (0x5C0 bytes)
PAD_RIGHT_STICK = 0x40           # post-deadzone right stick x, y (floats)
ACTION_TABLE = 0xD7B30EC         # u32 count, u64 array
ACTION_SIZE = 0x160
LOOK_LR, LOOK_UD = 390, 637
ACTION_VALUE_PTR = 0xD8          # -> entry {u32 source, float value}
ACTION_SCALE = 0x110
BEHAVIOUR_POOL = 0xAE76D78       # pool: u64 base, u32 elem size, u32 count
LOOK_INPUT_VTABLES = {0xA2F9230: "look", 0xA2F92D0: "look", 0xA2F9370: "look",
                      0xA2F8430: "aimlook"}
BEH_OWNER, BEH_META = 0x58, 0x48
PARAM_LIST_COUNT, PARAM_LIST_PTR, PARAM_ID = 476, 480, 24
FRAME_S = 1 / 30                 # the game runs a fixed 30 fps step (dt at IDA 0xE76885C)
DEG_PER_RAD = 57.29577951308232
# Fields that are non-zero only while the stick or camera moves.
DYNAMIC = ("pad", "LR", "UD", "V", "rate_dps", "MAG", "speedFrac")


def f32(b, o):
    return struct.unpack_from("<f", b, o)[0]


def u64(b, o):
    return struct.unpack_from("<Q", b, o)[0]


class Probe:
    def __init__(self, repl):
        self.r = repl
        count, arr = struct.unpack("<IQ", repl.read(BASE + ACTION_TABLE, 12))
        self.lr = arr + LOOK_LR * ACTION_SIZE
        self.ud = arr + LOOK_UD * ACTION_SIZE
        self.inputs = self._find_look_inputs()
        owner = self.inputs[0][1] if self.inputs else 0
        self.params = self._params(owner) if owner else {}

    def _find_look_inputs(self):
        pool = u64(self.r.read(BASE + BEHAVIOUR_POOL, 8), 0)
        head = self.r.read(pool, 16)
        base, size, count = u64(head, 0), *struct.unpack_from("<II", head, 8)
        found = []
        for i in range(count):
            vt = u64(self.r.read(base + i * size, 8), 0) - BASE
            if vt not in LOOK_INPUT_VTABLES:
                continue
            b = self.r.read(base + i * size, 0x60)
            found.append((base + i * size, u64(b, BEH_OWNER), u64(b, BEH_META),
                          LOOK_INPUT_VTABLES[vt]))
        return [f for f in found if f[1]]

    def _params(self, owner):
        head = self.r.read(owner + PARAM_LIST_COUNT, 12)
        n, ptr = struct.unpack_from("<I", head, 0)[0], u64(head, 4)
        out = {}
        for p in struct.unpack("<%dQ" % n, self.r.read(ptr, 8 * n)):
            pid = struct.unpack("<I", self.r.read(p + PARAM_ID, 4))[0]
            out[pid] = p
        return out

    def _float_param(self, pid):
        storage = u64(self.r.read(self.params[pid] + 0x38, 8), 0)
        return u64(self.r.read(storage + 0x10, 8), 0)

    def sample(self):
        pad = self.r.read(BASE + PAD_SLOT0 + PAD_RIGHT_STICK, 8)
        row = {"pad": struct.unpack("<2f", pad)}
        for name, a in (("LR", self.lr), ("UD", self.ud)):
            entry = u64(self.r.read(a + ACTION_VALUE_PTR, 8), 0)
            row[name] = f32(self.r.read(entry, 8), 4)
        for inst, _owner, _meta, kind in self.inputs:
            b = self.r.read(inst + 0xC0, 0xD0)
            row[kind + "@%x" % (inst & 0xFFFFFF)] = (
                f32(b, 0x08), f32(b, 0x28), f32(b, 0x68), f32(b, 0xC8), f32(b, 0xCC))
        if 58 in self.params:
            p58 = self.r.read(self.params[58], 0x90)
            v_ptr, out_ptr, s_ptr = u64(p58, 0x38), u64(p58, 0x40), u64(p58, 0x60)
            acc_ptr, dec_ptr, mag_ptr = u64(p58, 0x68), u64(p58, 0x70), u64(p58, 0x78)
            row["V"] = struct.unpack("<2f", self.r.read(v_ptr, 8))
            delta = struct.unpack("<2f", self.r.read(out_ptr, 8))
            row["rate_dps"] = tuple(d * DEG_PER_RAD / FRAME_S for d in delta)
            row["S"] = f32(self.r.read(s_ptr, 4), 0)
            row["acc/dec"] = (f32(self.r.read(acc_ptr, 4), 0), f32(self.r.read(dec_ptr, 4), 0))
            row["MAG"] = f32(self.r.read(mag_ptr, 4), 0)
            row["speedFrac"] = (f32(p58, 0x84), f32(p58, 0x88))
            row["maxHP"] = self._max_speeds(p58)
            # Model: rate = speedFrac * S * V * (MaxHeadingSpeed, MaxPitchSpeed), deg/s.
            row["model_dps"] = tuple(row["speedFrac"][k] * row["S"] * row["V"][k] * row["maxHP"][k]
                                     for k in (0, 1))
        return row

    def _max_speeds(self, p58):
        """MaxHeadingSpeed/MaxPitchSpeed of the contributor the apply uses (the last one)."""
        # sub_4B97680 indexes with the count at +0xC (active contributors), not +8.
        n, arr = struct.unpack_from("<I", p58, 0xC)[0], u64(p58, 0x10)
        last = u64(self.r.read(arr + 8 * (n - 1), 8), 0)
        return struct.unpack("<2f", self.r.read(last + 0xC, 8))


def main():
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 20.0
    probe = Probe(Repl())
    print("look inputs (inst, owner, meta, kind):",
          [(hex(i), hex(o), hex(m), k) for i, o, m, k in probe.inputs])
    print("params found:", sorted(k for k in probe.params if k in (55, 56, 57, 58, 60)))
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        t0 = time.monotonic()
        row = probe.sample()
        moving = any(abs(x) > 1e-6 for k in DYNAMIC if k in row
                     for x in (row[k] if isinstance(row[k], tuple) else (row[k],)))
        if moving:
            print(" ".join("%s=%s" % (k, tuple(round(x, 4) for x in v) if isinstance(v, tuple)
                                      else round(v, 4)) for k, v in row.items()), flush=True)
        time.sleep(max(0.0, FRAME_S - (time.monotonic() - t0)))


if __name__ == "__main__":
    main()

"""GTA VI (PPSA38500 v01.002.001) camera tuning patches, applied through ps5repl.

Memory only; a game restart undoes them. See notes/PATCHES.md and notes/input_pipeline.md.

* Look acceleration off: past a stick threshold (0.925 third person, 0.9 first person)
  the camera waits 0.25 s, then blends over 0.275 s to a faster curve. The thresholds
  become 2.0; the curve input is capped at 1, so the blend never starts.
* Speed slew off: each camera's look-speed param (id 58) limits how fast its turn speed
  follows the stick (8.4/s up, 9/s down), read through two pointers. Both are pointed
  at a 1000.0 constant in read-only data, so the speed follows within one frame.
* Axis snapping off: each look-input behaviour shrinks the minor axis within 20 deg of
  vertical and 10 deg of horizontal, so small off-axis motion is lost. Its enable byte
  (metadata +0x3C) becomes 0.

Usage: gta_tuning.py apply | revert
"""
import struct
import sys
import time

BASE = 0x400000
ACCEL_THRESHOLDS = {0xB1690C0: 0.925, 0xB169508: 0.9}   # third person, first person
ACCEL_OFF = 2.0

BEHAVIOUR_POOL = 0xAE76D78              # u64 -> {u64 base, u32 element size, u32 count}
LOOK_INPUT_VTABLES = {0xA2F9230, 0xA2F92D0, 0xA2F9370, 0xA2F8430}
BEH_OWNER = 0x58                        # look-input behaviour -> owning camera
BEH_META = 0x48                         # look-input behaviour -> its metadata
LOOK_META_VTABLES = {0xA2EA4D8, 0xA2EA498}   # on-foot look, aim look
SNAP_ENABLE = 0x3C                      # metadata: axis snapping on (1) / off (0)
PARAM_COUNT, PARAM_LIST = 476, 480      # camera: u32 count, u64 array of param objects
PARAM_ID = 24
LOOK_SPEED_ID = 58
LOOK_SPEED_VTABLE = 0x9FB0C00
SLEW_PTRS = (0x68, 0x70)                # param 58: -> accel, -> decel
CONST_1000 = 0x9AAA4B0                  # 1000.0f in read-only data
PARAMS_MAX = 1024
RESCAN_S = 30.0                         # cameras made later (vehicles, cutscenes)


def _u64(data, at=0):
    return struct.unpack_from("<Q", data, at)[0]


def _set_accel(repl, value_for):
    for off, stock in ACCEL_THRESHOLDS.items():
        repl.write(BASE + off, struct.pack("<f", value_for(stock)))


def _accel_off(repl):
    return all(struct.unpack("<f", repl.read(BASE + off, 4))[0] == ACCEL_OFF for off in ACCEL_THRESHOLDS)


class Tuning:
    """Keeps both patches applied; remembers the cameras it patched and their pointers."""

    def __init__(self):
        self.params = set()      # param 58 of each camera found
        self.original = {}       # param 58 address -> (accel ptr, decel ptr) we replaced
        self.metas = set()       # look-input metadata found
        self.snap_original = {}  # metadata address -> snap byte we replaced
        self.next_scan = 0.0

    def _is_look_speed(self, repl, param):
        head = repl.read(param, PARAM_ID + 4)
        return (_u64(head) == BASE + LOOK_SPEED_VTABLE
                and struct.unpack_from("<I", head, PARAM_ID)[0] == LOOK_SPEED_ID)

    def _camera_params(self, repl, camera):
        head = repl.read(camera + PARAM_COUNT, 12)
        count, array = struct.unpack_from("<I", head)[0], _u64(head, 4)
        if not 0 < count <= PARAMS_MAX:
            return []
        params = struct.unpack("<%dQ" % count, repl.read(array, 8 * count))
        return [p for p in params if self._is_look_speed(repl, p)]

    def _is_look_meta(self, repl, meta):
        return _u64(repl.read(meta, 8)) - BASE in LOOK_META_VTABLES

    def _scan(self, repl):
        """(param 58 of every camera with a look input, every look-input metadata)."""
        pool = _u64(repl.read(BASE + BEHAVIOUR_POOL, 8))
        head = repl.read(pool, 16)
        base, size, count = _u64(head), *struct.unpack_from("<II", head, 8)
        cameras, metas = set(), set()
        for i in range(count):
            element = base + i * size
            if _u64(repl.read(element, 8)) - BASE not in LOOK_INPUT_VTABLES:
                continue
            links = repl.read(element + BEH_META, BEH_OWNER + 8 - BEH_META)
            meta, owner = _u64(links), _u64(links, BEH_OWNER - BEH_META)
            if owner:
                cameras.add(owner)
            if meta and self._is_look_meta(repl, meta):
                metas.add(meta)
        params = {p for camera in cameras for p in self._camera_params(repl, camera)}
        return params, metas

    def _snap_off(self, repl, meta):
        snap = repl.read(meta + SNAP_ENABLE, 1)
        if snap == b"\x00":
            return
        self.snap_original.setdefault(meta, snap)
        repl.write(meta + SNAP_ENABLE, b"\x00")

    def _slew_off(self, repl, param):
        ptrs = struct.unpack("<2Q", repl.read(param + SLEW_PTRS[0], 16))
        if ptrs == (BASE + CONST_1000,) * 2:
            return False
        self.original.setdefault(param, ptrs)
        for off in SLEW_PTRS:
            # A live pointer: one aligned 8-byte store, so the game never reads half of it.
            repl.write(param + off, struct.pack("<Q", BASE + CONST_1000), live_code=True)
        return True

    def keep_applied(self, repl):
        """Applies whatever is missing; returns a short status line."""
        if not _accel_off(repl):
            _set_accel(repl, lambda stock: ACCEL_OFF)
        self.params = {p for p in self.params if self._is_look_speed(repl, p)}
        self.metas = {m for m in self.metas if self._is_look_meta(repl, m)}
        if time.monotonic() >= self.next_scan:
            params, metas = self._scan(repl)
            self.params |= params
            self.metas |= metas
            self.next_scan = time.monotonic() + RESCAN_S
        self.original = {p: ptrs for p, ptrs in self.original.items() if p in self.params}
        self.snap_original = {m: b for m, b in self.snap_original.items() if m in self.metas}
        for p in self.params:
            self._slew_off(repl, p)
        for m in self.metas:
            self._snap_off(repl, m)
        return "look accel off, slew off on %d cameras, snap off on %d look inputs" % (
            len(self.params), len(self.metas))

    def revert(self, repl):
        _set_accel(repl, lambda stock: stock)
        restored = 0
        for param, ptrs in self.original.items():
            if not self._is_look_speed(repl, param):
                continue
            for off, ptr in zip(SLEW_PTRS, ptrs):
                repl.write(param + off, struct.pack("<Q", ptr), live_code=True)
            restored += 1
        for meta, snap in self.snap_original.items():
            if self._is_look_meta(repl, meta):
                repl.write(meta + SNAP_ENABLE, snap)
        self.params, self.original = set(), {}
        self.metas, self.snap_original = set(), {}
        return restored


def main():
    from gta_gamestate import Repl
    if sys.argv[1:] == ["apply"]:
        print(Tuning().keep_applied(Repl()))
    elif sys.argv[1:] == ["revert"]:
        # A fresh process does not know the original pointers: only the accel thresholds
        # are restored; the slew patch lasts until the game rebuilds its cameras.
        print("look accel restored; slew pointers restored on %d cameras" % Tuning().revert(Repl()))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()

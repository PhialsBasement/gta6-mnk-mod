"""GTA VI (PPSA38500 v01.002.001): no weapon spread for the player.

The player's shots go where the reticle points, at any bloom; other peds keep their
spread. no_spread.asm hooks the weapon-spread update and the AccuracySpread and
RecoilAccuracyMax getters. ENTRIES has the same form as a CheatRunner cheat
({offset, on, off}: the cave, then the hooks), so gta_cheats toggles it like the others.
"""
import struct

CAVE = 0x8F6B400
# nasm -f bin no_spread.asm (test_no_spread.py checks it matches)
CAVE_CODE = bytes.fromhex(
    "e90a000000e936000000e94a0000004889f84883e0f0483b059308d704751653c60519bbd10401e80900"
    "0000c6050dbbd104005bc3554889e54157e9a68678f9803df9bad104017505c5f857c0c3554889e54157"
    "e9bd9e78f9803de0bad104017505c5f857c0c3554889e54157e964a078f9")
STOCK_PROLOGUE = bytes.fromhex("554889e54157")    # push rbp; mov rbp, rsp; push r15
# Hooked function, and its entry point in the cave (fixed jmp slots at the cave's start).
HOOKS = [
    (0x26F3AE0, CAVE + 0),    # weapon-spread update (ped*)
    (0x26F5310, CAVE + 5),    # AccuracySpread getter
    (0x26F54D0, CAVE + 10),   # RecoilAccuracyMax getter
]


def _jmp(at, target):
    return b"\xe9" + struct.pack("<i", target - (at + 5)) + b"\x90"


def _entry(addr, on, off):
    return {"offset": "%X" % addr, "on": on.hex(), "off": off.hex()}


ENTRIES = [_entry(CAVE, CAVE_CODE, bytes(len(CAVE_CODE)))] + \
          [_entry(addr, _jmp(addr, target), STOCK_PROLOGUE) for addr, target in HOOKS]

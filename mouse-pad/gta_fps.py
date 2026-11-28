"""GTA VI (PPSA38500 v01.002.001) frame-rate unlock, applied through ps5repl.

Ported from HSgod's GTA VI FPS unlocker (https://github.com/HSgod/ps5-fpsunlocker-gta6),
which works with a 60 Hz output such as Remote Play:

* the two frame-rate writers load the target fps instead of the settings value;
* the game timer's minimum frame time becomes 1/3000 s (code that sets it, and the live
  values), so the game runs at normal speed at any frame rate instead of speeding up;
* the live target frame time and frame lock are set so it takes effect mid-session.

Memory only; a game restart undoes it. Usage: gta_fps.py apply [fps]
"""
import struct
import sys

BASE = 0x400000
DEFAULT_FPS = 60
MIN_FRAME_S = 1 / 3000            # RAGE's own floor (0x39AEC33E)
TIMER_FLOOR_PER_S = 3000
TIMER_FLOORS = (0xABAB49C, 0xABAB4A0)   # float: fwTimer minimum / target frame time (s)
TARGET_FRAME_US = 0xE3BE220       # u32: 1000000 / fps
FRAME_LOCK = 0xE7BBB08            # u8: 0xFF = auto
FRAME_LOCK_AUTO = 0xFF


def _code_patches(fps):
    """(address, stock bytes, patched bytes) for each code site."""
    fps_imm = struct.pack("<I", fps)
    return [
        (0x3F73E51, bytes.fromhex("8b831c0e0000"), b"\xb8" + fps_imm + b"\x90"),            # mov eax, fps
        (0x40D2BE1, bytes.fromhex("418b8604020000"), b"\xb8" + fps_imm + b"\x66\x90"),      # mov eax, fps
        (0x3F73ECD, bytes.fromhex("8b8014060000"),
         b"\xb8" + struct.pack("<I", TIMER_FLOOR_PER_S) + b"\x90"),                         # mov eax, 3000
        (0x41EC831, bytes.fromhex("c5fa110567ec9b06"), b"\x90" * 8),                        # no floor reset
    ]


def keep_applied(repl, fps=DEFAULT_FPS):
    """Applies the unlock where the game has the stock code; returns a short status line."""
    patches = _code_patches(fps)
    current = [repl.read(BASE + addr, len(new)) for addr, _, new in patches]
    if any(cur not in (stock, new) for cur, (_, stock, new) in zip(current, patches)):
        return "fps unlock skipped: the frame-rate code is already changed (another FPS mod?)"
    for cur, (addr, _, new) in zip(current, patches):
        if cur != new:
            repl.write(BASE + addr, new, live_code=True)
    floor = struct.pack("<f", MIN_FRAME_S)
    for addr in TIMER_FLOORS:
        if repl.read(BASE + addr, 4) != floor:
            repl.write(BASE + addr, floor)
    target_us = struct.pack("<I", 1000000 // fps)
    if repl.read(BASE + TARGET_FRAME_US, 4) != target_us:
        repl.write(BASE + TARGET_FRAME_US, target_us)
        # Auto: the game re-derives its vsync divider from the new target (0x44A2E60).
        repl.write(BASE + FRAME_LOCK, bytes([FRAME_LOCK_AUTO]))
    return "fps unlocked to %d" % fps


def main():
    from gta_gamestate import Repl
    if len(sys.argv) >= 2 and sys.argv[1] == "apply":
        fps = int(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_FPS
        print(keep_applied(Repl(), fps))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()

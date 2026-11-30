"""Small code patches for the running game: groups applied all or none, and cave cheats in
the CheatRunner form gta_cheats toggles."""
import struct

BASE = 0x400000


def apply_sites(repl, sites):
    """sites: (address, stock bytes, patched bytes). Writes every site that still holds the
    stock bytes; if any site holds something else (another mod got there), writes nothing.
    Returns True if the group is now patched."""
    current = [repl.read(BASE + addr, len(new)) for addr, _, new in sites]
    if any(cur not in (stock, new) for cur, (_, stock, new) in zip(current, sites)):
        return False
    for cur, (addr, _, new) in zip(current, sites):
        if cur != new:
            repl.write(BASE + addr, new, live_code=True)
    return True


def jmp_over(at, target, length):
    """jmp rel32 from `at` to `target`, padded with nops to `length` bytes."""
    return b"\xe9" + struct.pack("<i", target - (at + 5)) + b"\x90" * (length - 5)


def jz_to(at, target):
    """jz rel32 (6 bytes) from `at` to `target`."""
    return b"\x0f\x84" + struct.pack("<i", target - (at + 6))


def cave_cheat_entries(cave, code, hooks):
    """CheatRunner-form entries ({offset, on, off}): the cave first, then the hooks.
    hooks: (address, stock bytes there, patched bytes branching into the cave)."""
    def entry(addr, on, off):
        return {"offset": "%X" % addr, "on": on.hex(), "off": off.hex()}
    return [entry(cave, code, bytes(len(code)))] + [entry(addr, new, stock) for addr, stock, new in hooks]

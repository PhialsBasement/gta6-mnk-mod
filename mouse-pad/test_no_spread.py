"""Checks for the no-spread cheat: the embedded cave is the assembly source, every hook
jumps to its entry slot, the hooked bytes are the stock ones, and the cave reads nothing
from the execute-only code pages."""
import os
import re
import struct
import subprocess
import tempfile

import gta_nospread as ns

HERE = os.path.dirname(os.path.abspath(__file__))
EBOOT = "/mnt/models/re/gta6-ps5/eboot.bin"
CODE_FILE_OFFSET = 0x4000        # code segment: vaddr 0 at this file offset
CODE_END = 0x8F6C000             # first address after the game's code pages


def test_embedded_code_matches_the_assembly_source():
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "no_spread.bin")
        subprocess.run(["nasm", "-f", "bin", os.path.join(HERE, "no_spread.asm"), "-o", out], check=True)
        with open(out, "rb") as f:
            assert f.read() == ns.CAVE_CODE


def test_each_hook_jumps_to_its_entry_slot():
    for addr, target in ns.HOOKS:
        hooked = ns._jmp(addr, target)
        assert len(hooked) == len(ns.STOCK_PROLOGUE)
        assert addr + 5 + struct.unpack("<i", hooked[1:5])[0] == target


def test_entry_slots_jump_to_the_wrappers():
    """Each slot is a 5-byte jmp, and the wrapper behind it ends by continuing its own function."""
    from capstone import Cs, CS_ARCH_X86, CS_MODE_64
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    continuations = sorted(int(i.op_str, 16) for i in md.disasm(ns.CAVE_CODE, ns.CAVE)
                           if i.mnemonic == "jmp" and int(i.op_str, 16) < ns.CAVE)
    expected = sorted(addr + len(ns.STOCK_PROLOGUE) for addr, _ in ns.HOOKS)
    assert continuations == expected, [hex(c) for c in continuations]
    for _, slot in ns.HOOKS:
        assert ns.CAVE_CODE[slot - ns.CAVE] == 0xE9


def test_stock_bytes_match_the_game_file():
    if not os.path.exists(EBOOT):
        return
    with open(EBOOT, "rb") as f:
        for addr, _ in ns.HOOKS:
            f.seek(CODE_FILE_OFFSET + addr)
            assert f.read(len(ns.STOCK_PROLOGUE)) == ns.STOCK_PROLOGUE, hex(addr)


def test_cave_reads_no_memory_in_the_code_pages():
    """PS5 code pages are execute-only: no RIP-relative read or lea may point into them."""
    from capstone import Cs, CS_ARCH_X86, CS_MODE_64
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    for i in md.disasm(ns.CAVE_CODE, ns.CAVE):
        if i.mnemonic in ("call", "jmp") or "[" not in i.op_str:
            continue
        m = re.search(r"\[rip ([+-]) (0x[0-9a-f]+)\]", i.op_str)
        if not m:
            continue
        target = i.address + i.size + (1 if m.group(1) == "+" else -1) * int(m.group(2), 16)
        assert target >= CODE_END, "reads code page %x at %x" % (target, i.address)


def test_cave_fits_before_the_cheat_caves():
    cheat_caves_start = 0x8F6BE00
    assert ns.CAVE + len(ns.CAVE_CODE) <= cheat_caves_start


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
                print("ok", name)
            except AssertionError as e:
                print("FAIL", name, e)

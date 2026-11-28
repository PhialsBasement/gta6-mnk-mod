"""Tests for gta_gadgets. Run: python3 test_gadgets.py (needs nasm)"""
import os
import struct
import subprocess
import tempfile

import gta_gadgets as g

HERE = os.path.dirname(os.path.realpath(__file__))


def test_embedded_code_matches_the_assembly_source():
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "cave.bin")
        subprocess.run(["nasm", "-f", "bin", os.path.join(HERE, "gadget_grant.asm"), "-o", out], check=True)
        assert open(out, "rb").read() == g.CAVE_CODE


def test_hook_jumps_to_the_cave():
    addr, stock, hooked = g.HOOK
    assert len(stock) == len(hooked) == 6 and hooked[0] == 0xE9 and hooked[5] == 0x90
    assert addr + 5 + struct.unpack("<i", hooked[1:5])[0] == g.CAVE


def test_stock_bytes_match_the_game_file():
    """The pickup call in eboot.bin is exactly the stock bytes the hook expects."""
    eboot = "/mnt/models/re/gta6-ps5/eboot.bin"
    if not os.path.exists(eboot):
        return
    addr, stock, _ = g.HOOK
    with open(eboot, "rb") as f:
        f.seek(0x4000 + addr)                    # code segment: vaddr 0 at file offset 0x4000
        assert f.read(len(stock)) == stock


def test_cave_copy_of_the_replaced_instructions_continues_the_function():
    """`original` repeats exactly the bytes the hook replaced, then jumps right after them."""
    addr, stock, _ = g.HOOK
    code = g.CAVE_CODE
    at = code.rfind(stock)
    assert at != -1 and code[at + len(stock)] == 0xE9
    back = g.CAVE + at + len(stock) + 5 + struct.unpack("<i", code[at + len(stock) + 1:at + len(stock) + 5])[0]
    assert back == addr + len(stock), hex(back)


def test_cave_reads_no_memory_in_the_code_pages():
    """PS5 code pages are execute-only: a data read from them (a table in the cave) faults,
    so no RIP-relative read or address (lea) may point into them."""
    import re
    from capstone import Cs, CS_ARCH_X86, CS_MODE_64
    code_end = 0x8F6C000                     # first address after the game's code pages
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    for i in md.disasm(g.CAVE_CODE, g.CAVE):
        if i.mnemonic in ("call", "jmp") or "[" not in i.op_str:
            continue
        m = re.search(r"\[rip ([+-]) (0x[0-9a-f]+)\]", i.op_str)
        if not m:
            continue                         # through a register: heap or stack
        target = i.address + i.size + (1 if m.group(1) == "+" else -1) * int(m.group(2), 16)
        assert target >= code_end, "reads code page %x at %x" % (target, i.address)


if __name__ == "__main__":
    for name, test in sorted(globals().items()):
        if name.startswith("test_"):
            try:
                test()
                print("ok", name)
            except AssertionError as e:
                print("FAIL", name, e)

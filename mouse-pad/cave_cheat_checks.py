"""Checks shared by the cave cheats (gta_nospread, gta_trackers), run on a module's CAVE,
CAVE_CODE and ENTRIES: the embedded cave is the assembly source, every hook site holds the stock
bytes in the game file and branches into the cave, the cave reads nothing from the
execute-only code pages, and it fits in its space."""
import os
import re
import subprocess
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
EBOOT = "/mnt/models/re/gta6-ps5/eboot.bin"
CODE_FILE_OFFSET = 0x4000        # code segment: vaddr 0 at this file offset
CODE_END = 0x8F6C000             # first address after the game's code pages


def hooks(mod):
    """(address, stock bytes, patched bytes) of every entry but the cave."""
    return [(int(e["offset"], 16), bytes.fromhex(e["off"]), bytes.fromhex(e["on"]))
            for e in mod.ENTRIES if int(e["offset"], 16) != mod.CAVE]


def embedded_code_matches_the_assembly_source(mod, asm_name):
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "cave.bin")
        subprocess.run(["nasm", "-f", "bin", os.path.join(HERE, asm_name), "-o", out], check=True)
        with open(out, "rb") as f:
            assert f.read() == mod.CAVE_CODE


def each_hook_branches_into_the_cave(mod):
    from capstone import Cs, CS_ARCH_X86, CS_MODE_64
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    for addr, stock, new in hooks(mod):
        assert len(new) == len(stock), hex(addr)
        first = next(md.disasm(new, addr, 1))
        assert first.mnemonic in ("jmp", "je"), "%x: %s" % (addr, first.mnemonic)
        target = int(first.op_str, 16)
        assert mod.CAVE <= target < mod.CAVE + len(mod.CAVE_CODE), "%x -> %x" % (addr, target)


def stock_bytes_match_the_game_file(mod):
    if not os.path.exists(EBOOT):
        return
    with open(EBOOT, "rb") as f:
        for addr, stock, _ in hooks(mod):
            f.seek(CODE_FILE_OFFSET + addr)
            assert f.read(len(stock)) == stock, hex(addr)


def cave_reads_no_memory_in_the_code_pages(mod):
    """PS5 code pages are execute-only: no RIP-relative read or lea may point into them."""
    from capstone import Cs, CS_ARCH_X86, CS_MODE_64
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    for i in md.disasm(mod.CAVE_CODE, mod.CAVE):
        if i.mnemonic in ("call", "jmp") or i.mnemonic.startswith("j") or "[" not in i.op_str:
            continue
        m = re.search(r"\[rip ([+-]) (0x[0-9a-f]+)\]", i.op_str)
        if not m:
            continue                         # through a register: heap or stack
        target = i.address + i.size + (1 if m.group(1) == "+" else -1) * int(m.group(2), 16)
        assert target >= CODE_END, "reads code page %x at %x" % (target, i.address)


def cave_fits_before(mod, next_space):
    assert mod.CAVE + len(mod.CAVE_CODE) <= next_space, hex(mod.CAVE + len(mod.CAVE_CODE))


def run(checks):
    failed = 0
    for name, fn in checks:
        try:
            fn()
            print("ok", name)
        except AssertionError as e:
            failed += 1
            print("FAIL", name, e)
    return failed

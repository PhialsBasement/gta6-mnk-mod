"""Checks for the no-spread cheat's cave and hooks."""
import sys

import cave_cheat_checks as c
import gta_nospread as mod

NEXT_SPACE = 0x8F6B500           # True-GTA's ending cave starts here


def test_embedded_code_matches_the_assembly_source():
    c.embedded_code_matches_the_assembly_source(mod, "no_spread.asm")


def test_each_hook_branches_into_the_cave():
    c.each_hook_branches_into_the_cave(mod)


def test_stock_bytes_match_the_game_file():
    c.stock_bytes_match_the_game_file(mod)


def test_cave_reads_no_memory_in_the_code_pages():
    c.cave_reads_no_memory_in_the_code_pages(mod)


def test_cave_fits_in_its_space():
    c.cave_fits_before(mod, NEXT_SPACE)


def test_wrappers_continue_their_own_functions():
    """The jumps out of the cave land right after each hooked function's replaced prologue."""
    from capstone import Cs, CS_ARCH_X86, CS_MODE_64
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    continuations = sorted(int(i.op_str, 16) for i in md.disasm(mod.CAVE_CODE, mod.CAVE)
                           if i.mnemonic == "jmp" and int(i.op_str, 16) < mod.CAVE)
    assert continuations == sorted(a + len(mod.STOCK_PROLOGUE) for a, _ in mod.HOOKS), [hex(x) for x in continuations]


if __name__ == "__main__":
    sys.exit(1 if c.run(sorted((n, f) for n, f in globals().items() if n.startswith("test_"))) else 0)

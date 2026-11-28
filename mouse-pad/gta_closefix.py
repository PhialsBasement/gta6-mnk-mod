"""GTA VI (PPSA38500 v01.002.001) close-game fix, applied through ps5repl.

Closing the game from the PS menu after loading a save hangs and ends in CE-108255-1:
on the way out the game runs a synchronous save-data space check (SAVEDATAA00 /
SPACECHECK00.dat) that does not return. HSgod's fix (https://github.com/HSgod/ps5-fpsunlocker-gta6,
root cause found by Eizovoid) skips the check: it reports success (ebx = 0) and jumps to
where the game handles the result.

Memory only; a game restart undoes it. Usage: gta_closefix.py apply
"""
import sys

import gta_codepatch

SITES = [
    # lea rbx, [rbp-0x1ac]  ->  xor ebx, ebx; jmp 0x6574710
    (0x65742C0, bytes.fromhex("488d9d54feffff"), bytes.fromhex("31dbe949040000")),
]


def keep_applied(repl):
    if gta_codepatch.apply_sites(repl, SITES):
        return "close fix on"
    return "close fix skipped: the close-game code is already changed (another mod?)"


def main():
    from gta_gamestate import Repl
    if sys.argv[1:] == ["apply"]:
        print(keep_applied(Repl()))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()

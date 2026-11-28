"""GTA VI (PPSA38500 v01.002.001): gives the player the story tools early.

The key cloner, slim jim, dye pack jammer, tracker jammer, cut-off tool and snap gun are
inventory items (`tool_*`) the story hands out. `grant` hooks the game's cheat-input handler
with gadget_grant.asm: the next time it runs (every input frame), one of each tool is added
to the player's inventory the way pickups add items, then the hook is removed.

Usage: gta_gadgets.py grant
"""
import struct
import sys
import time

import gta_codepatch

BASE = gta_codepatch.BASE
CAVE = 0x8F6B100
# nasm -f bin gadget_grant.asm (test_gadgets.py checks it matches)
CAVE_CODE = bytes.fromhex(
    "803df9bdd104010f856f01000041544883ec10c605e6bdd10403488b058f0bd7044885c00f844c010000"
    "8bb89c000000e82b4eb7f84885c00f8438010000488b40184885c00f842b0100004c8ba0980100004d85"
    "e40f841b010000c6059ebdd104104889e74c89e6ba41897180b90100000041b8c80394bc4531c9e86010"
    "79fa8b0424890587bdd104c60570bdd104114889e74c89e6ba51c7a3b1b90100000041b8c80394bc4531"
    "c9e8321079fa8b042489055dbdd104c60542bdd104124889e74c89e6ba67d94286b90100000041b8c803"
    "94bc4531c9e8041079fa8b0424890533bdd104c60514bdd104134889e74c89e6ba765b1b31b901000000"
    "41b8c80394bc4531c9e8d60f79fa8b0424890509bdd104c605e6bcd104144889e74c89e6ba5a128545b9"
    "0100000041b8c80394bc4531c9e8a80f79fa8b04248905dfbcd104c605b8bcd104154889e74c89e6ba60"
    "6691eeb90100000041b8c80394bc4531c9e87a0f79fa8b04248905b5bcd104c6058abcd104024883c410"
    "415c554889e54157e9af14b4fd")
CHEAT_INPUT = 0x6AAC730       # the cheat-input handler
# Its first instructions (push rbp; mov rbp, rsp; push r15) become jmp CAVE; nop. The cave
# runs a copy of them before going on with the handler.
HOOK = (CHEAT_INPUT, bytes.fromhex("554889e54157"),
        b"\xe9" + struct.pack("<i", CAVE - (CHEAT_INPUT + 5)) + b"\x90")
FLAG = 0xDC86F00              # writable, unused (zero) data
RESULTS = 0xDC86F10
TOOLS = ["key cloner", "slim jim", "dye pack jammer", "tracker jammer", "cut-off tool", "snap gun"]
GRANT, DONE, NO_PLAYER = 1, 2, 3
ADDING = 0x10                 # 0x10 + n: adding tool n (the last value shows where it stopped)
WAIT_S = 10.0                 # the handler runs every input frame
POLL_S = 0.1
SETTLE_S = 1.0                # after the grant starts, for all six adds to finish


def _unhook(repl):
    addr, stock, hooked = HOOK
    gta_codepatch.apply_sites(repl, [(addr, hooked, stock)])


def _wait_for_cave(repl):
    end = time.monotonic() + WAIT_S
    flag = GRANT
    while flag == GRANT and time.monotonic() < end:
        time.sleep(POLL_S)
        flag = repl.read(BASE + FLAG, 1)[0]
    if flag != GRANT and flag != DONE:
        time.sleep(SETTLE_S)
        flag = repl.read(BASE + FLAG, 1)[0]
    return flag


def grant(repl):
    addr, stock, _ = HOOK
    if repl.read(BASE + addr, len(stock)) != stock:
        return ["not granted: the cheat-input handler is already changed (another mod?)"]
    # With the hook off nothing runs the cave, so it can be (re)written whatever it holds.
    repl.write(BASE + CAVE, CAVE_CODE)
    repl.write(BASE + RESULTS, bytes(4 * len(TOOLS)))
    repl.write(BASE + FLAG, bytes([GRANT]))
    if not gta_codepatch.apply_sites(repl, [HOOK]):
        repl.write(BASE + FLAG, b"\x00")
        return ["not granted: the cheat-input handler is already changed (another mod?)"]
    flag = _wait_for_cave(repl)
    _unhook(repl)
    if flag == GRANT:
        repl.write(BASE + FLAG, b"\x00")
        return ["not granted: the cheat-input handler did not run within %gs (paused or loading?)" % WAIT_S]
    if flag == NO_PLAYER:
        return ["not granted: no player inventory (not in gameplay?)"]
    if ADDING <= flag < ADDING + len(TOOLS):
        return ["not granted: stopped while adding the %s" % TOOLS[flag - ADDING]]
    results = struct.unpack("<%dI" % len(TOOLS), repl.read(BASE + RESULTS, 4 * len(TOOLS)))
    return ["%-16s add result 0x%08x" % (name, r) for name, r in zip(TOOLS, results)]


def main():
    from gta_gamestate import Repl
    if sys.argv[1:] != ["grant"]:
        print(__doc__)
        return
    print("\n".join(grant(Repl())))


if __name__ == "__main__":
    main()

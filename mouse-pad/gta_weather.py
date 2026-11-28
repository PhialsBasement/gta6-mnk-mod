"""GTA VI (PPSA38500 v01.002.001) weather fix, applied through ps5repl.

In 01.002.001 the weather never leaves its winter list, so it stays sunny (Rockstar
fixed it in 01.002.002). This is VI-Patch's weather fix (weather code by idarius,
in-game month fix by ZiZc3, https://github.com/ZiZc3/VI-Patch): where the game copies
the weather state (0x14E7406), it jumps to new code that picks the season's weather
list from the in-game month. The new code is moved from VI-Patch's 0x8F69400, which
the Unlimited Health cheat also uses, to unused space at 0x8F6B000; its three data
reads and the jump back were re-aimed so they reach the same addresses.

Memory only; a game restart undoes it. Usage: gta_weather.py apply
"""
import sys

BASE = 0x400000
CAVE = 0x8F6B000
CAVE_CODE = bytes.fromhex(
    "488b15c1c082048b0dcb16d80483f90b772affc183f90c720231c969c9ab000000c1e909"
    "440fb70594c082044439c1730b48c1ea2048c1e2204809ca498917e9ccc357f8")
HOOK = 0x14E7406
HOOK_STOCK = bytes.fromhex("488b15bbfc2a0c498917")    # mov rdx, [weather]; mov [r15], rdx
HOOK_ON = bytes.fromhex("e9f53ba8070f1f440000")       # jmp CAVE; nop


def keep_applied(repl):
    """Applies the fix if the game has the stock code; returns a short status line."""
    hook = repl.read(BASE + HOOK, len(HOOK_ON))
    if hook == HOOK_ON:
        return "weather fix on"
    if hook != HOOK_STOCK:
        return "weather fix skipped: the weather code is already changed (another mod?)"
    cave = repl.read(BASE + CAVE, len(CAVE_CODE))
    if cave != CAVE_CODE:
        if any(cave):
            return "weather fix skipped: its space at 0x8F6B000 is in use"
        repl.write(BASE + CAVE, CAVE_CODE)              # nothing runs it until the hook is on
    repl.write(BASE + HOOK, HOOK_ON, live_code=True)
    return "weather fix on"


def main():
    from gta_gamestate import Repl
    if sys.argv[1:] == ["apply"]:
        print(keep_applied(Repl()))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()

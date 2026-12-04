"""GTA VI (PPSA38500 v01.002.001): unlimited health for the player, lethal hits included.

ChawalAndDeigh's Unlimited Health only drops damage smaller than the current health, so
one-shots still kill. god_health.asm drops every fall in the player's health through the
pool's add and set functions, unless the pool is already at 0. ENTRIES has the CheatRunner
form gta_cheats toggles.
"""
import gta_codepatch

CAVE = 0x8F69300
# nasm -f bin god_health.asm (test_health.py checks it matches)
CAVE_CODE = bytes.fromhex(
    "4c8b0da929d7044d85c90f84bd0000004d8b41204d85c00f84b0000000458b801c0200004181f8ef4924"
    "ae740d4181f887b672e40f8593000000418b899c00000089c82500003e003d00000600757e488d15426a"
    "80058b421485c07470440fb6424d4181f8ff000000746281e1ffff01000fafc84401c1488b42204885c0"
    "744d0fb704483dffff00007442488b52304885d2743941c1e0044a837c020800742d4a833c020074264a"
    "0faf4402084a0304024885c07417488b40204885c0740e4c3b0dea28d7047505483b7868c331c0ffc0c3"
    "cccccccccccccccccccccccccccce905000000e93e000000505152415041518b475085c07e1e3d000080"
    "7f7317c5f97ec185c9790fe8f4feffff7508415941585a5958c3415941585a5958554889e54157e99e20"
    "09f9505152415041518b475085c07e1d3d0000807f7316c5f82e4750730fe8b7feffff7508415941585a"
    "5958c3415941585a5958554889e54156e9f10b09f9")
ENTRY_OFFSET = 0xE0              # the cave's entry slots: +0xE0 (add), +0xE5 (set)
HEALTH_ADD = 0x1FFB4C0           # add a delta to a health pool
HEALTH_SET = 0x1FFA050           # set a health pool's value
# (address, stock prologue, patched bytes)
HOOKS = [
    (HEALTH_ADD, bytes.fromhex("554889e54157"),    # push rbp; mov rbp, rsp; push r15
     gta_codepatch.jmp_over(HEALTH_ADD, CAVE + ENTRY_OFFSET, 6)),
    (HEALTH_SET, bytes.fromhex("554889e54156"),    # push rbp; mov rbp, rsp; push r14
     gta_codepatch.jmp_over(HEALTH_SET, CAVE + ENTRY_OFFSET + 5, 6)),
]
ENTRIES = gta_codepatch.cave_cheat_entries(CAVE, CAVE_CODE, HOOKS)

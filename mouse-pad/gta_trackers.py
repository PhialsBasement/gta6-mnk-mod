"""GTA VI (PPSA38500 v01.002.001): no advanced vehicle trackers.

Trackers are vehicle custom items in the "tracker" slot. The advanced kinds
(advanced_tracker, advanced_tracker_alarm, military_tracker, aircraft_tracker) are never
fitted, read back as no item in scripts, and are taken off the player's vehicle the first frame
the vehicle HUD sees one, so their pings stop. basic_tracker is left alone. See
no_advanced_tracker.asm. ENTRIES has the CheatRunner form gta_cheats toggles.
"""
import gta_codepatch

CAVE = 0x8F6B5F0
# nasm -f bin no_advanced_tracker.asm (test_trackers.py checks it matches)
CAVE_CODE = bytes.fromhex(
    "e90f000000e93a000000e9b1000000e97e0000004885f674208b461c3d5fa2d8bc74133d1cf74721740c"
    "3d3eddfd6c74053deceb9d497501c3554889e54157e9220f0fff837f10007c3d534889fbe83400000048"
    "8b43084885c074298b0881f95fa2d8bc741681f91cf74721740e81f93eddfd6c740681f9eceb9d497507"
    "48c700000000005bc3554889e54157e9a4c7e4fd3d5fa2d8bc74133d1cf74721740c3d3eddfd6c74053d"
    "eceb9d49741280bd10ffffff000f84fd7129f9e9d06e29f95152565741504151415241535050488b8540"
    "ffffff8bb89c000000e8801473f74885c0740d4889c78b342431d2e89e97ddf95858415b415a41594158"
    "5f5e5a5931c0e9a74a29f9")
STOCK_PROLOGUE = bytes.fromhex("554889e54157")    # push rbp; mov rbp, rsp; push r15
ADD_ITEM = 0x805C550          # queue a custom item fit (component*, definition*, ...)
GET_ITEM = 0x6DB7E20          # GET_VEHICLE_CUSTOM_ITEM script command handler
READER_ADVANCED_JZ = 0x2202590  # vehicle HUD reader: jz to its advanced-tracker branch
READER_ADVANCED = 0x2202BD5     # ... that branch
READER_FLAG_TEST = 0x2202573    # vehicle HUD reader: cmp byte [rbp-0xF0], 0 (7 bytes)
# (address, stock bytes, patched bytes); the cave's entry slots are +0, +5, +10, +15.
HOOKS = [
    (ADD_ITEM, STOCK_PROLOGUE, gta_codepatch.jmp_over(ADD_ITEM, CAVE + 0, 6)),
    (GET_ITEM, STOCK_PROLOGUE, gta_codepatch.jmp_over(GET_ITEM, CAVE + 5, 6)),
    (READER_ADVANCED_JZ, gta_codepatch.jz_to(READER_ADVANCED_JZ, READER_ADVANCED),
     gta_codepatch.jz_to(READER_ADVANCED_JZ, CAVE + 10)),
    (READER_FLAG_TEST, bytes.fromhex("80bd10ffffff00"), gta_codepatch.jmp_over(READER_FLAG_TEST, CAVE + 15, 7)),
]
ENTRIES = gta_codepatch.cave_cheat_entries(CAVE, CAVE_CODE, HOOKS)

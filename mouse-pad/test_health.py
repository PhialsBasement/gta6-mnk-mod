"""Checks for the unlimited health cheat's cave and hooks. The behaviour tests run the cave in
unicorn against a fake player whose health pool holds 100 HP."""
import json
import os
import struct
import sys

import cave_cheat_checks as c
import gta_health as mod

NEXT_SPACE = 0x8F69600           # ChawalAndDeigh's Unlimited Stamina cave starts here
COMMUNITY_FILE = os.path.join(os.path.dirname(c.HERE), "data", "cheats", "chawalanddeigh.json")

PLAYER_PED = 0xDCDBCB0           # god_health.asm's addresses
ENTITY_POOL = 0xE76FD98
HEAP = 0x20000000                # fake game objects
PED, MODEL, HANDLES, SLOTS, ENTITY, OWNER = (HEAP + 0x100 * i for i in range(6))
PLAYER_POOL, OTHER_POOL = HEAP + 0x1000, HEAP + 0x2000
PLAYER_MODEL_HASH = 0xAE2449EF
PLAYER_HANDLE = 0x60000          # bits 0x3E0000 must read 0x60000; slot index 0
STACK_TOP = 0x30000000
RETURN_ADDRESS = 0x40000000      # where a dropped call returns to
CURRENT_HP = 100.0


def test_embedded_code_matches_the_assembly_source():
    c.embedded_code_matches_the_assembly_source(mod, "god_health.asm")


def test_each_hook_branches_into_the_cave():
    c.each_hook_branches_into_the_cave(mod)


def test_stock_bytes_match_the_game_file():
    c.stock_bytes_match_the_game_file(mod)


def test_cave_reads_no_memory_in_the_code_pages():
    c.cave_reads_no_memory_in_the_code_pages(mod)


def test_cave_fits_in_its_space():
    c.cave_fits_before(mod, NEXT_SPACE)


def test_player_check_is_the_community_code_unchanged():
    with open(COMMUNITY_FILE) as f:
        doc = json.load(f)
    cave = next(m for m in doc["mods"] if m["name"] == "Unlimited Health")["memory"][0]
    assert int(cave["offset"], 16) == mod.CAVE
    community_check = bytes.fromhex(cave["on"])
    assert mod.CAVE_CODE[:len(community_check)] == community_check


def run_hook(hook, pool, value):
    """Calls the hooked function `hook` on `pool` with `value` in xmm0 through the cave.
    Returns True if the game's function would run, False if the call was dropped."""
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_64, UC_HOOK_CODE
    from unicorn.x86_const import UC_X86_REG_RDI, UC_X86_REG_RSP, UC_X86_REG_XMM0
    uc = Uc(UC_ARCH_X86, UC_MODE_64)
    for base, size in ((mod.CAVE & ~0xFFF, 0x1000), (PLAYER_PED & ~0xFFF, 0x1000),
                       (ENTITY_POOL & ~0xFFF, 0x1000), (HEAP, 0x3000), (STACK_TOP - 0x1000, 0x1000),
                       (RETURN_ADDRESS, 0x1000), (hook & ~0xFFF, 0x1000)):
        uc.mem_map(base, size)
    uc.mem_write(mod.CAVE, mod.CAVE_CODE)
    q = lambda addr, v: uc.mem_write(addr, struct.pack("<Q", v))
    d = lambda addr, v: uc.mem_write(addr, struct.pack("<I", v))
    q(PLAYER_PED, PED)
    q(PED + 0x20, MODEL)
    d(MODEL + 0x21C, PLAYER_MODEL_HASH)
    d(PED + 0x9C, PLAYER_HANDLE)
    d(ENTITY_POOL + 0x14, 1)               # slot stride
    q(ENTITY_POOL + 0x20, HANDLES)         # HANDLES[0] = 0: not 0xFFFF
    q(ENTITY_POOL + 0x30, SLOTS)
    q(SLOTS, ENTITY)
    q(SLOTS + 8, 1)
    q(ENTITY + 0x20, OWNER)
    q(OWNER + 0x68, PLAYER_POOL)
    for p in (PLAYER_POOL, OTHER_POOL):
        uc.mem_write(p + 0x50, struct.pack("<f", CURRENT_HP))
    uc.reg_write(UC_X86_REG_RSP, STACK_TOP - 8)
    q(STACK_TOP - 8, RETURN_ADDRESS)
    uc.reg_write(UC_X86_REG_RDI, pool)
    uc.reg_write(UC_X86_REG_XMM0, struct.unpack("<I", struct.pack("<f", value))[0])
    continuation = hook + 6
    stopped_at = []

    def on_code(emu, address, size, _):
        if address in (RETURN_ADDRESS, continuation):
            stopped_at.append(address)
            emu.emu_stop()
    uc.hook_add(UC_HOOK_CODE, on_code)
    patched = next(new for addr, _, new in mod.HOOKS if addr == hook)
    entry = hook + 5 + struct.unpack("<i", patched[1:5])[0]    # the hook's jmp rel32 target
    uc.emu_start(entry, 0, count=500)
    assert stopped_at, "cave never returned"
    return stopped_at[0] == continuation


def test_lethal_damage_to_the_player_is_dropped():
    assert not run_hook(mod.HEALTH_ADD, PLAYER_POOL, -1000.0)


def test_small_damage_to_the_player_is_dropped():
    assert not run_hook(mod.HEALTH_ADD, PLAYER_POOL, -1.0)


def test_healing_the_player_runs():
    assert run_hook(mod.HEALTH_ADD, PLAYER_POOL, 25.0)


def test_damage_to_another_pool_runs():
    assert run_hook(mod.HEALTH_ADD, OTHER_POOL, -1000.0)


def test_setting_the_player_to_zero_is_dropped():
    assert not run_hook(mod.HEALTH_SET, PLAYER_POOL, 0.0)


def test_setting_the_player_lower_is_dropped():
    assert not run_hook(mod.HEALTH_SET, PLAYER_POOL, CURRENT_HP - 1)


def test_setting_the_player_higher_runs():
    assert run_hook(mod.HEALTH_SET, PLAYER_POOL, CURRENT_HP + 100)


def test_setting_another_pool_to_zero_runs():
    assert run_hook(mod.HEALTH_SET, OTHER_POOL, 0.0)


if __name__ == "__main__":
    sys.exit(1 if c.run(sorted((n, f) for n, f in globals().items() if n.startswith("test_"))) else 0)

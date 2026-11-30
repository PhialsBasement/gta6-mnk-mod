"""Checks for the no-advanced-trackers cheat's cave and hooks."""
import sys

import cave_cheat_checks as c
import gta_trackers as mod

NEXT_SPACE = 0x8F6B880           # VI-Patch's names cave starts here


def test_embedded_code_matches_the_assembly_source():
    c.embedded_code_matches_the_assembly_source(mod, "no_advanced_tracker.asm")


def test_each_hook_branches_into_the_cave():
    c.each_hook_branches_into_the_cave(mod)


def test_stock_bytes_match_the_game_file():
    c.stock_bytes_match_the_game_file(mod)


def test_cave_reads_no_memory_in_the_code_pages():
    c.cave_reads_no_memory_in_the_code_pages(mod)


def test_cave_fits_in_its_space():
    c.cave_fits_before(mod, NEXT_SPACE)


def test_advanced_kinds_are_the_four_tracker_items():
    """The cave compares against exactly the joaat hashes of the four advanced tracker items."""
    def joaat(s):
        h = 0
        for ch in s.encode():
            h = (h + ch) & 0xFFFFFFFF
            h = (h + (h << 10)) & 0xFFFFFFFF
            h ^= h >> 6
        h = (h + (h << 3)) & 0xFFFFFFFF
        h ^= h >> 11
        return (h + (h << 15)) & 0xFFFFFFFF
    for name in ("advanced_tracker", "advanced_tracker_alarm", "military_tracker", "aircraft_tracker"):
        assert joaat(name).to_bytes(4, "little") in mod.CAVE_CODE, name
    assert joaat("basic_tracker").to_bytes(4, "little") not in mod.CAVE_CODE


if __name__ == "__main__":
    sys.exit(1 if c.run(sorted((n, f) for n, f in globals().items() if n.startswith("test_"))) else 0)

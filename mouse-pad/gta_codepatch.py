"""Applies a group of small code patches to the running game, all or none."""

BASE = 0x400000


def apply_sites(repl, sites):
    """sites: (address, stock bytes, patched bytes). Writes every site that still holds the
    stock bytes; if any site holds something else (another mod got there), writes nothing.
    Returns True if the group is now patched."""
    current = [repl.read(BASE + addr, len(new)) for addr, _, new in sites]
    if any(cur not in (stock, new) for cur, (_, stock, new) in zip(current, sites)):
        return False
    for cur, (addr, _, new) in zip(current, sites):
        if cur != new:
            repl.write(BASE + addr, new, live_code=True)
    return True

"""GTA VI (PPSA38500 v01.002.001) cheats toggled through ps5repl, with PS5 notifications.

Cheats come from community CheatRunner files in the project's data/cheats: each
is code caves (new code in free space, 'off' bytes all zero) plus hooks (jumps into
them). Enabling writes the caves before the hooks, so a hook never points at missing
code; disabling restores only the hooks and leaves the caves in place. Hooks are
rewritten with atomic 8-byte stores (ps5repl awrite), so no thread runs a half written
instruction, and the game is never paused: pausing it with ptrace corrupts its memory.
Every write first checks the bytes are what the cheat file says.
"""
import json
import os
import queue
import threading

import gta_health
import gta_nospread
import gta_trackers
from gta_gamestate import Repl

CHEAT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "data", "cheats")
BASE = 0x400000   # GTA's eboot base (ps5repl `base`)

# File, and the cheats taken from it, in key order. TeeKay87's health and ammo patch the
# same game code as ChawalAndDeigh's, so only its money cheats are used. Unlimited Health
# is the mod's own (gta_health), in ChawalAndDeigh's cave space.
CHEAT_SOURCES = [
    ("chawalanddeigh.json", ["Unlimited Stamina", "Max Relationship",
                             "Clear Wanted Level", "Infinite Ammo", "Max Criminal Profile"]),
    ("teekay87.json", ["No Money Decrease", "No Money Confiscation"]),
]


def load_cheats():
    """[(name, entries)] in key order: health, the community cheats, then the mod's own."""
    cheats = [("Unlimited Health", gta_health.ENTRIES)]
    for fname, wanted in CHEAT_SOURCES:
        with open(os.path.join(CHEAT_DIR, fname)) as f:
            doc = json.load(f)
        mods = {mod["name"]: mod["memory"] for mod in doc["mods"]}
        for name in wanted:
            cheats.append((name, mods[name]))
    cheats.append(("No Weapon Spread", gta_nospread.ENTRIES))
    cheats.append(("No Advanced Trackers", gta_trackers.ENTRIES))
    return cheats


def _is_cave(entry):
    return not any(bytes.fromhex(entry["off"]))


def is_on(repl, entries):
    hook = next(e for e in entries if not _is_cave(e))
    cur = repl.read(BASE + int(hook["offset"], 16), len(bytes.fromhex(hook["on"])))
    return cur.hex() == hook["on"].lower()


def _hooks_off(repl, entries):
    for e in entries:
        if _is_cave(e):
            continue
        cur = repl.read(BASE + int(e["offset"], 16), len(bytes.fromhex(e["off"])))
        if cur != bytes.fromhex(e["off"]):
            return False
    return True


def set_cheat(repl, entries, on):
    # On: caves first, then the hooks into them. Off: only the hooks are restored; the
    # caves stay, because a game thread may still be running in one (or return into it)
    # and blanking it would crash the game. Unhooked, nothing reaches them.
    hooks = [e for e in entries if not _is_cave(e)]
    if on and _hooks_off(repl, entries):
        # Nothing jumps into the caves yet, so they can be (re)written whatever they hold
        # (e.g. an older version of the cheat left there).
        for e in entries:
            if _is_cave(e):
                addr, want = BASE + int(e["offset"], 16), bytes.fromhex(e["on"])
                if repl.read(addr, len(want)) != want:
                    repl.write(addr, want)
    for e in hooks:
        addr = BASE + int(e["offset"], 16)
        want, have = (e["on"], e["off"]) if on else (e["off"], e["on"])
        want, have = bytes.fromhex(want), bytes.fromhex(have)
        cur = repl.read(addr, len(want))
        if cur == want:
            continue
        if cur != have:
            raise RuntimeError("unexpected bytes at %x: wrong game version?" % addr)
        # A hook is live code: swap it atomically so no thread runs it half done.
        repl.write(addr, want, live_code=True)


class Actions:
    """Cheat toggles and notifications, done on a thread with their own ps5repl
    connection so the input loop never waits for the console."""

    def __init__(self):
        self.cheats = load_cheats()
        self._queue = queue.Queue()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def toggle(self, index):
        if 0 <= index < len(self.cheats):
            self._queue.put(("toggle", index))

    def notify(self, text):
        self._queue.put(("notif", text))

    def close(self):
        self._queue.put(None)

    def _do(self, repl, job):
        kind, arg = job
        if kind == "notif":
            repl.command("notif " + arg)
            return
        name, entries = self.cheats[arg]
        on = not is_on(repl, entries)
        set_cheat(repl, entries, on)
        text = "%s: %s" % (name, "ON" if on else "OFF")
        print("cheat " + text, flush=True)
        repl.command("notif " + text)

    def _run(self):
        repl = None
        while True:
            job = self._queue.get()
            if job is None:
                break
            try:
                repl = repl or Repl()
                self._do(repl, job)
            except (OSError, ValueError, RuntimeError) as e:
                print("ps5 action %s failed: %s" % (job, e), flush=True)
                if repl:
                    repl.close()
                repl = None
        if repl:
            repl.close()

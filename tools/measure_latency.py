"""Measures the input delay from mouse-pad to the game: how long after mouse-pad sends a
right-stick change the game's own stick value (pad slot +0x40, read through ps5repl)
shows it. Both sides are timed with this PC's monotonic clock.

1. Run mouse-pad with --send-log /tmp/sends.log
2. Run: measure_latency.py record 60 /tmp/game.log   (move the mouse in short bursts
   with pauses of at least half a second; read-only)
3. Run: measure_latency.py analyse /tmp/sends.log /tmp/game.log

The delay includes chiaki-ng, the network, the PS5's pad input and up to one game
frame (33 ms) of waiting for the game's next pad read.
"""
import os
import statistics
import struct
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "mouse-pad"))
from gta_gamestate import Repl  # noqa: E402

BASE = 0x400000
PAD_SLOT0 = 0xE063630
RIGHT_STICK = 0x40            # x, y floats after the game's deadzone
CENTRE_BYTES = (127, 128)     # both read as zero by the game
REST_S = 0.3                  # a burst starts after at least this long at rest
MATCH_WINDOW_S = 1.0          # a game change later than this is not the same burst


def record(seconds, out_path):
    repl = Repl()
    addr = BASE + PAD_SLOT0 + RIGHT_STICK
    last = None
    reads = 0
    end = time.monotonic() + seconds
    with open(out_path, "w") as out:
        while time.monotonic() < end:
            raw = repl.read(addr, 8)
            now = time.monotonic()
            reads += 1
            if raw == last:
                continue
            last = raw
            out.write("%.6f %.4f %.4f\n" % (now, *struct.unpack("<2f", raw)))
    print("recorded %d reads in %gs (%.2f ms per read)" % (reads, seconds, 1000 * seconds / reads))


def load(path, moving):
    rows = []
    for line in open(path):
        t, a, b = line.split()
        rows.append((float(t), moving(a, b)))
    return rows


def transitions(rows):
    """Times the signal starts moving after REST_S at rest, and times it comes to rest."""
    starts, stops = [], []
    rest_since = rows[0][0] if rows and not rows[0][1] else None
    was_moving = False
    for t, moving in rows:
        if moving and not was_moving and rest_since is not None and t - rest_since >= REST_S:
            starts.append(t)
        if not moving and was_moving:
            stops.append(t)
            rest_since = t
        was_moving = moving
    return starts, stops


def delays(sent_times, game_times):
    out = []
    for t in sent_times:
        later = [g - t for g in game_times if 0 <= g - t <= MATCH_WINDOW_S]
        if later:
            out.append(1000 * min(later))
    return out


def report(name, values):
    if not values:
        print("%s: no matched events" % name)
        return
    q = statistics.quantiles(values, n=10) if len(values) >= 2 else [values[0]] * 9
    print("%s: n=%d  median %.0f ms  10%% %.0f ms  90%% %.0f ms  min %.0f  max %.0f" % (
        name, len(values), statistics.median(values), q[0], q[-1], min(values), max(values)))


def analyse(sends_path, game_path):
    sends = load(sends_path, lambda x, y: int(x) not in CENTRE_BYTES or int(y) not in CENTRE_BYTES)
    game = load(game_path, lambda x, y: float(x) != 0.0 or float(y) != 0.0)
    sent_starts, sent_stops = transitions(sends)
    game_starts, game_stops = transitions(game)
    report("motion start  (send -> game sees it)", delays(sent_starts, game_starts))
    report("motion stop   (send -> game sees it)", delays(sent_stops, game_stops))


def main():
    if len(sys.argv) == 4 and sys.argv[1] == "record":
        record(float(sys.argv[2]), sys.argv[3])
    elif len(sys.argv) == 4 and sys.argv[1] == "analyse":
        analyse(sys.argv[2], sys.argv[3])
    else:
        print(__doc__)


if __name__ == "__main__":
    main()

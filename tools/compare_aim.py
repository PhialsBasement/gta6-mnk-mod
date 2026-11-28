"""Compare mouse-pad.py aim conversion before and after, against a simulated game.

Game model: the game reads the stick once per frame (30 fps) at a random phase,
after a random network delay, and turns stick * speed * frame mouse-counts' worth.
A perfect converter turns exactly what the mouse moved, the same every time.

Each case is run over many random frame phases. "ratio" = counts turned / counts
moved: avg should be 1.00, and min-max shows how inconsistent it is (1.00-1.00
means every repeat of the same motion turned the same amount).

Usage: compare_aim.py OLD_MOUSE_PAD_PY NEW_MOUSE_PAD_PY
"""
import importlib.machinery
import importlib.util
import inspect
import random
import sys
from types import SimpleNamespace

SPEED_COUNTS_PER_S = 4000.0   # mouse-pad.py default --speed
GAME_FRAME_S = 1 / 30         # GTA VI on PS5, assumed 30 fps
NETWORK_JITTER_S = 0.004      # assumed chiaki-ng delay spread, 0-4 ms
REPEATS = 60                  # random frame phases per case


def load(path, name):
    # Explicit loader so a backup file without a .py suffix still loads.
    loader = importlib.machinery.SourceFileLoader(name, path)
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_case(mod, motion, seconds, seed):
    args = SimpleNamespace(window=0.012, frame=GAME_FRAME_S, carry=1.0,
                           lut=None, deadzone=0.18, curve=1.0)
    axis = mod.Axis()
    takes_time = "now" in inspect.signature(axis.step).parameters
    rng = random.Random(seed)
    next_read = rng.uniform(0, GAME_FRAME_S)
    t, turned, in_flight, seen = 0.0, 0.0, [], 0.0
    while t < seconds:
        counts = motion(t, mod.TICK)
        if takes_time:
            axis.step(counts, t, args, SPEED_COUNTS_PER_S)
        else:
            axis.step(counts, args, SPEED_COUNTS_PER_S)
        in_flight.append((t + rng.uniform(0, NETWORK_JITTER_S), axis.d))
        t += mod.TICK
        while in_flight and in_flight[0][0] <= next_read:
            seen = in_flight.pop(0)[1]
        if t >= next_read:
            turned += seen * SPEED_COUNTS_PER_S * GAME_FRAME_S
            next_read += GAME_FRAME_S
    return turned


def slow_drag(counts_per_s):
    owed = {"frac": 0.0}

    def motion(_t, tick):
        owed["frac"] += counts_per_s * tick
        whole = int(owed["frac"])
        owed["frac"] -= whole
        return whole
    return motion


def flick(total_counts):
    sent = {"done": False}

    def motion(_t, _tick):
        if sent["done"]:
            return 0
        sent["done"] = True
        return total_counts
    return motion


CASES = [
    # (label, motion factory, counts moved, seconds simulated)
    ("slow drag  50 counts/s for 2 s", lambda: slow_drag(50), 100, 2.0),
    ("slow drag 100 counts/s for 2 s", lambda: slow_drag(100), 200, 2.0),
    ("drag     1000 counts/s for 2 s", lambda: slow_drag(1000), 2000, 2.0),
    ("small flick  20 counts", lambda: flick(20), 20, 0.5),
    ("flick       100 counts", lambda: flick(100), 100, 0.5),
]


def summarize(mod, factory, moved, seconds):
    ratios = [run_case(mod, factory(), seconds, s) / moved for s in range(REPEATS)]
    return sum(ratios) / len(ratios), min(ratios), max(ratios)


def main():
    old, new = load(sys.argv[1], "old_pad"), load(sys.argv[2], "new_pad")
    print(f"{'case':32s} {'before: avg (min-max)':24s} {'after: avg (min-max)':24s}")
    for label, factory, moved, seconds in CASES:
        b = summarize(old, factory, moved, seconds)
        a = summarize(new, factory, moved, seconds)
        print(f"{label:32s} {b[0]:4.2f} ({b[1]:4.2f}-{b[2]:4.2f})        "
              f"{a[0]:4.2f} ({a[1]:4.2f}-{a[2]:4.2f})")


if __name__ == "__main__":
    main()

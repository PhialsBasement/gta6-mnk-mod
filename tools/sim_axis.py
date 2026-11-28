"""Simulate mouse-pad.py's Axis against a game that samples the stick once per frame.

Game model: at each frame boundary the game reads the current stick value d
(already linearised by stick_for, so d is the fraction of max turn rate) and
turns d * speed * frame mouse-counts' worth. A perfect converter turns exactly
the counts the mouse moved, the same every time.

Usage: sim_axis.py MOUSE_PAD_PY [window_s ...]
"""
import importlib.util
import random
import sys
from types import SimpleNamespace

spec = importlib.util.spec_from_file_location("mousepad", sys.argv[1])
mp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mp)

SPEED = 4000.0          # script default: counts/s for full stick
FRAME = 1 / 30          # script default game frame time
TRIALS = 40             # random frame phases per case


def make_args(window):
    return SimpleNamespace(window=window, frame=FRAME, carry=1.0,
                           lut=None, deadzone=0.18, curve=1.0)


def simulate(axis_cls, window, motion, seconds, seed):
    """motion(t) -> counts this tick. Returns total counts the game turned."""
    rng = random.Random(seed)
    args, axis = make_args(window), axis_cls()
    next_frame = rng.uniform(0, FRAME)
    t, turned = 0.0, 0.0
    while t < seconds:
        axis.step(motion(t), args, SPEED)
        t += mp.TICK
        if t >= next_frame:
            turned += axis.d * SPEED * FRAME   # game reads the stick once per frame
            next_frame += FRAME
    return turned


def steady(counts_per_s):
    state = {"frac": 0.0}

    def motion(_t):
        state["frac"] += counts_per_s * mp.TICK
        n = int(state["frac"])
        state["frac"] -= n
        return n
    return motion


def flick(total_counts):
    return lambda t: total_counts if t < mp.TICK / 2 else 0


def stats(values, expected):
    ratios = [v / expected for v in values]
    mean = sum(ratios) / len(ratios)
    return mean, min(ratios), max(ratios)


def report(name, axis_cls, window):
    print(f"{name}, window={window * 1000:.0f} ms")
    for cps in (50, 100, 200, 1000):
        runs = [simulate(axis_cls, window, steady(cps), 2.0, s) for s in range(TRIALS)]
        m, lo, hi = stats(runs, cps * 2.0)
        print(f"  slow drag {cps:5d} counts/s: turned/moved avg {m:4.2f} (range {lo:4.2f}-{hi:4.2f})")
    for n in (20, 100, 400):
        runs = [simulate(axis_cls, window, flick(n), 0.5, s) for s in range(TRIALS)]
        m, lo, hi = stats(runs, n)
        print(f"  flick {n:4d} counts:          turned/moved avg {m:4.2f} (range {lo:4.2f}-{hi:4.2f})")


class FixedAxis(mp.Axis):
    """Same as Axis, but small amounts are kept instead of halved away."""

    def step(self, counts, a, speed):
        self.owed += counts
        d = max(-1.0, min(1.0, self.owed / (speed * a.window)))
        self.owed -= d * speed * mp.TICK
        cap = speed * a.frame * a.carry
        self.owed = max(-cap, min(cap, self.owed))
        self.d = d
        if not d:
            return 0.0
        mag = mp.stick_for(abs(d), a)
        return mag if d > 0 else -mag


class FrameAxis(mp.Axis):
    """Hold each stick value for exactly one game frame, so the game reads it once.

    A new frame-long hold starts as soon as motion arrives while idle, then holds
    follow back to back while counts are owed. Each hold pays d * speed * frame.
    """

    def __init__(self):
        super().__init__()
        self.hold_left = 0.0

    def step(self, counts, a, speed):
        self.owed += counts
        self.hold_left -= mp.TICK
        if self.hold_left <= 1e-9:
            self.hold_left = 0.0
            self.d = 0.0
            if abs(self.owed) >= 0.5:
                self.d = max(-1.0, min(1.0, self.owed / (speed * a.frame)))
                self.owed -= self.d * speed * a.frame
                cap = speed * a.frame * a.carry
                self.owed = max(-cap, min(cap, self.owed))
                self.hold_left = a.frame
        if not self.d:
            return 0.0
        mag = mp.stick_for(abs(self.d), a)
        return mag if self.d > 0 else -mag


def simulate_real(axis_cls, motion, seconds, seed, game_frame, delay_jitter):
    """Like simulate(), but the game's frame time differs from ours and each
    stick change reaches the console after a random network delay."""
    rng = random.Random(seed)
    args, axis = make_args(0.012), axis_cls()   # 0.012 = mouse-pad.py's default window
    next_frame = rng.uniform(0, game_frame)
    t, turned, pending, seen = 0.0, 0.0, [], 0.0
    while t < seconds:
        axis.step(motion(t), args, SPEED)
        pending.append((t + rng.uniform(0, delay_jitter), axis.d))
        t += mp.TICK
        while pending and pending[0][0] <= next_frame:
            seen = pending.pop(0)[1]
        if t >= next_frame:
            turned += seen * SPEED * game_frame
            next_frame += game_frame
    return turned


def report_real(name, axis_cls, game_frame, jitter):
    print(f"{name}, game frame {1 / game_frame:.1f} fps, network jitter 0-{jitter * 1000:.0f} ms")
    for n in (20, 100):
        runs = [simulate_real(axis_cls, flick(n), 0.5, s, game_frame, jitter) for s in range(TRIALS)]
        m, lo, hi = stats(runs, n)
        print(f"  flick {n:4d} counts: turned/moved avg {m:4.2f} (range {lo:4.2f}-{hi:4.2f})")
    runs = [simulate_real(axis_cls, steady(100), 2.0, s, game_frame, jitter) for s in range(TRIALS)]
    m, lo, hi = stats(runs, 200)
    print(f"  slow drag 100 counts/s: turned/moved avg {m:4.2f} (range {lo:4.2f}-{hi:4.2f})")


if __name__ == "__main__":
    windows = [float(w) for w in sys.argv[2:]] or [0.012]
    for w in windows:
        report("current", mp.Axis, w)
        report("fixed  ", FixedAxis, w)
    report("frame-hold", FrameAxis, 0.0)
    for gf, jit in ((1 / 30, 0.0), (1 / 29.5, 0.0), (1 / 30, 0.004), (1 / 29.5, 0.008)):
        report_real("current (12 ms)", mp.Axis, gf, jit)
        report_real("frame-hold     ", FrameAxis, gf, jit)

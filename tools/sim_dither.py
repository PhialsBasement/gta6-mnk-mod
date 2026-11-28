"""Slow mouse drags through mouse-pad.py's Axis, with and without dithering.

Game model: reads the stick once per frame (30 fps), as the 8-bit value the virtual
DualSense sends (to8 in mouse-pad.py), converted back the way the PS5 pad code does
(byte * 1/127 - 1.003937), and turns linearly. 1.00 = turned exactly what was moved.
"""
import importlib.machinery
import importlib.util
import os
import random
from types import SimpleNamespace

loader = importlib.machinery.SourceFileLoader("mp", os.path.join(os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "mouse-pad"), "mouse-pad.py"))
spec = importlib.util.spec_from_loader("mp", loader)
mp = importlib.util.module_from_spec(spec)
loader.exec_module(mp)

SPEED = 16000.0          # counts/s for full stick, the x4 look-scale setting
FRAME = 1 / 30
SECONDS = 3.0
REPEATS = 20


CENTRE_DEADZONE = 0.005   # the two centre bytes (+-0.0039) are lost in the game's deadzone


def game_value(stick):
    byte = max(0, min(255, int(127.5 + stick * 127.5 + 0.5)))   # mouse-pad.py to8
    v = byte * 0.007874015718698502 - 1.003937005996704          # PS5 pad conversion
    return 0.0 if abs(v) < CENTRE_DEADZONE else v


def run(counts_per_s, dither, seed):
    args = SimpleNamespace(frame=FRAME, carry=1.0, lut=None, deadzone=0.0, curve=1.0)
    axis = mp.Axis()
    if not dither:
        axis.dither = lambda want: want
    rng = random.Random(seed)
    next_read, t, frac, turned = rng.uniform(0, FRAME), 0.0, 0.0, 0.0
    while t < SECONDS:
        frac += counts_per_s * mp.TICK
        n = int(frac)
        frac -= n
        out = axis.step(n, t, args, SPEED)
        t += mp.TICK
        if t >= next_read:
            turned += game_value(out) * SPEED * FRAME
            next_read += FRAME
    return turned / (counts_per_s * SECONDS)


for cps in (20, 50, 100, 200, 400):
    off = sum(run(cps, False, s) for s in range(REPEATS)) / REPEATS
    on = sum(run(cps, True, s) for s in range(REPEATS)) / REPEATS
    print("drag %4d counts/s: turned/moved  no dither %5.2f   dither %5.2f" % (cps, off, on))

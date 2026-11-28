"""Replays a steady horizontal mouse drag through mouse-pad's Axis and samples the
stick the way the game would: once per game frame, with network jitter."""
import importlib.util
import os
import random
import statistics
import sys
import types

spec = importlib.util.spec_from_file_location("mp", os.path.join(os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "mouse-pad"), "mouse-pad.py"))
mp = importlib.util.module_from_spec(spec)
sys.modules["evdev"] = types.SimpleNamespace(ecodes=types.SimpleNamespace(**{n: i for i, n in enumerate(
    "KEY_W KEY_S KEY_A KEY_D KEY_KP8 KEY_KP5 KEY_KP2 KEY_KP4 KEY_KP6 KEY_KP7 KEY_KP9 KEY_KP1 KEY_KP3 KEY_I KEY_K KEY_J KEY_L BTN_LEFT BTN_RIGHT BTN_MIDDLE BTN_SIDE BTN_EXTRA KEY_SPACE KEY_ENTER KEY_LEFTCTRL KEY_H KEY_BACKSPACE KEY_R KEY_T KEY_E KEY_F KEY_TAB KEY_PAGEUP KEY_Q KEY_PAGEDOWN KEY_LEFTSHIFT KEY_C KEY_CAPSLOCK KEY_UP KEY_DOWN KEY_LEFT KEY_RIGHT KEY_G KEY_Z KEY_B KEY_LEFTALT KEY_COMMA KEY_DOT KEY_M KEY_V KEY_ESC KEY_P KEY_F12 KEY_F5 KEY_X KEY_F1 KEY_F2 KEY_F3 KEY_F4 KEY_F6 KEY_F7 KEY_F8 KEY_F9 KEY_F10 KEY_LEFTBRACE KEY_RIGHTBRACE".split())}))
spec.loader.exec_module(mp)

SPEED = 16000            # the user's --speed
FRAME_S = 1 / 30         # mouse-pad's --frame default
GAME_FRAME_S = 1 / 30    # what the game actually runs at (assumed)
JITTER_S = 0.004         # Remote Play input delivery jitter (assumed, +-)
DRAG_COUNTS_PER_S = 3000
MOUSE_HZ = 1000
DURATION_S = 1.0

args = types.SimpleNamespace(frame=FRAME_S, carry=1.0, deadzone=0.18, curve=1.0, lut=mp.load_curve())
axis = mp.Axis()
random.seed(1)
sent = []   # (time, stick value on the wire)
t, next_mouse, carry = 0.0, 0.0, 0.0
while t < DURATION_S:
    counts = 0
    if t >= next_mouse:
        carry += DRAG_COUNTS_PER_S / MOUSE_HZ
        counts = int(carry); carry -= counts
        next_mouse += 1 / MOUSE_HZ
    sent.append((t, axis.step(counts, t, args, SPEED)))
    t += mp.TICK

def value_at(time):
    v = 0.0
    for ts, val in sent:
        if ts > time:
            break
        v = val
    return v

seen = []
frame_t = 0.0137
while frame_t < DURATION_S - 0.01:
    seen.append(value_at(frame_t + random.uniform(-JITTER_S, JITTER_S)))
    frame_t += GAME_FRAME_S
print("curve:", "measured" if args.lut else "deadzone 0.18")
print("stick the game sees per frame:", " ".join("%.2f" % v for v in seen))
print("mean %.3f  stdev %.3f  zero frames %d/%d" % (statistics.mean(seen), statistics.pstdev(seen),
      sum(1 for v in seen if v == 0), len(seen)))

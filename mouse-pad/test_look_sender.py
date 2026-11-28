"""Tests for look_sender against a simulated game. Run: python3 test_look_sender.py

The simulated game reads the stick once per 1/30 s frame, with Remote Play jitter, and
turns by look_model's rate for the bytes it read times the frame time, like the real one.
"""
import math
import random
import statistics

import look_model as lm
import look_sender as ls

LOOK_SCALE = 4.0
FOOT = lm.LookModel(lm.ON_FOOT_CURVE, lm.ON_FOOT_MAX_SPEEDS, LOOK_SCALE)
SPEED = 16000                                  # the user's --speed: counts/s for the fastest turn
DEG_PER_COUNT = FOOT.max_rate() / SPEED        # 842 deg/s / 16000 = 0.0526 deg per count
TICK_S = 0.001                                 # mouse-pad's loop
JITTER_S = 0.004                               # Remote Play input jitter, +-
SETTLE_S = 0.2                                 # after the mouse stops, before comparing


def simulate(counts_per_s, duration_s, seed=1, frame_s=ls.GAME_FRAME_S):
    """Mouse moving at counts_per_s(t) = (x, y) for duration_s, with the game running at
    frame_s per frame. Returns (mouse_deg, camera_deg, per-frame camera heading in deg)."""
    rng = random.Random(seed)
    sender = ls.LookSender({"foot": FOOT}, rng=random.Random(seed + 1000))
    owed = [0.0, 0.0]
    moved = [0, 0]
    sent = []                                  # (time, bx, by)
    t = 0.0
    while t < duration_s + SETTLE_S:
        dx = dy = 0
        if t < duration_s:
            vx, vy = counts_per_s(t)
            owed[0] += vx * TICK_S
            owed[1] += vy * TICK_S
            dx, dy = int(owed[0]), int(owed[1])
            owed[0] -= dx
            owed[1] -= dy
            moved[0] += dx
            moved[1] += dy
        sent.append((t, *sender.step(t, dx, dy, DEG_PER_COUNT, "foot", frame_s)))
        t += TICK_S
    camera = [0.0, 0.0]
    per_frame = []
    read_t = rng.uniform(0, frame_s)
    i = 0
    while read_t < t:
        seen = read_t - rng.uniform(0, JITTER_S)      # the game sees input sent a little earlier
        while i + 1 < len(sent) and sent[i + 1][0] <= seen:
            i += 1
        rate_h, rate_p = FOOT.rate_of_bytes(sent[i][1], sent[i][2])
        camera[0] += rate_h * frame_s
        camera[1] += rate_p * frame_s
        per_frame.append(rate_h * frame_s)
        read_t += frame_s
    mouse = [moved[0] * DEG_PER_COUNT, moved[1] * DEG_PER_COUNT]
    return mouse, camera, per_frame


SEEDS = range(1, 11)


def test_steady_drag_turns_as_far_as_the_mouse():
    for seed in SEEDS:
        mouse, camera, per_frame = simulate(lambda t: (3000, 0), 1.0, seed)
        assert abs(camera[0] - mouse[0]) < 0.01 * mouse[0], (seed, mouse, camera)
        assert abs(camera[1]) < 0.5, (seed, camera)    # a straight swipe stays level
        steady = per_frame[3:27]                       # frames fully inside the drag
        spread = statistics.pstdev(steady) / statistics.mean(steady)
        assert spread < 0.05, (seed, spread)           # no doubled or dropped frames


def test_slow_drag_is_not_lost():
    for seed in SEEDS:
        mouse, camera, _ = simulate(lambda t: (60, 20), 2.0, seed)   # ~3 deg/s: fine aiming
        for k in (0, 1):
            assert abs(camera[k] - mouse[k]) < 0.05 * mouse[k] + 0.05, (seed, mouse, camera)


def test_flick_turns_as_far_as_the_mouse():
    peak = 0.95 * SPEED                                   # just under the fastest turn
    flick = lambda t: (peak * math.sin(math.pi * t / 0.15), 0)     # 0.15 s flick
    for seed in SEEDS:
        mouse, camera, _ = simulate(flick, 0.15, seed)
        assert abs(camera[0] - mouse[0]) < 0.03 * mouse[0], (seed, mouse, camera)


def test_faster_than_the_game_is_capped_not_stored():
    """Past the fastest turn the excess is dropped, so the camera never keeps turning
    after the mouse stops."""
    _, camera, per_frame = simulate(lambda t: (3 * SPEED, 0), 0.5)
    fastest_per_frame = FOOT.max_rate() * ls.GAME_FRAME_S
    assert max(per_frame) <= fastest_per_frame * 1.001
    assert per_frame[-1] == 0.0                            # stopped once the mouse did


def test_frame_rate_unlocked_to_60():
    """With the game at 60 fps the sender averages over 1/60 s, so each of the twice as
    many reads still gets exactly one frame of motion."""
    sixty_fps_frame_s = 1 / 60
    for seed in SEEDS:
        mouse, camera, per_frame = simulate(lambda t: (3000, 0), 1.0, seed, sixty_fps_frame_s)
        assert abs(camera[0] - mouse[0]) < 0.01 * mouse[0], (seed, mouse, camera)
        steady = per_frame[6:54]
        assert statistics.pstdev(steady) / statistics.mean(steady) < 0.05


def test_diagonal_keeps_its_direction():
    mouse, camera, _ = simulate(lambda t: (2000, 700), 1.0)
    assert abs(math.atan2(camera[1], camera[0]) - math.atan2(mouse[1], mouse[0])) < math.radians(1)


if __name__ == "__main__":
    for name, test in sorted(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)

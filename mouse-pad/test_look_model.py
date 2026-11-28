"""Tests for look_model. Run: python3 test_look_model.py"""
import math

import look_model as lm

LOOK_SCALE = 4.0
FOOT = lm.LookModel(lm.ON_FOOT_CURVE, lm.ON_FOOT_MAX_SPEEDS, LOOK_SCALE)
AIM = lm.LookModel(lm.AIM_CURVE, lm.AIM_MAX_SPEEDS, LOOK_SCALE)


def close(a, b, tolerance):
    return abs(a - b) <= tolerance


def test_matches_live_capture():
    """A frame captured live (input_pipeline.md §5): deadzone slider 4 (0.206), scale 4,
    V = (0.5806, -0.1042) turned the camera 48.97-49.07 deg/s heading."""
    capture_deadzone = 0.206
    model = lm.LookModel(lm.ON_FOOT_CURVE, lm.ON_FOOT_MAX_SPEEDS, LOOK_SCALE, deadzone=capture_deadzone)
    vx, vy = 0.5806, -0.1042
    t = math.hypot(vx, vy) / LOOK_SCALE
    f = capture_deadzone + (1 - capture_deadzone) * t          # stick float giving that V
    k = f / math.hypot(vx, vy)
    heading, _ = model.rate(vx * k, vy * k)
    assert close(heading, 48.97, 0.15), heading


def test_inverse_reproduces_rate():
    """stick(rate) fed back through rate() gives the same rate, slow to fast, any angle."""
    for model in (FOOT, AIM):
        # Pitch is the slower axis, so its maximum is reachable in every direction.
        reachable = model.rate(0.0, 1.0)[1]
        for speed in (0.05, 0.5, 3.0, 20.0, 100.0, 0.95 * reachable):
            for angle_deg in (0, 10, 37, 90, 145, 200, 300):
                a = math.radians(angle_deg)
                wanted = (speed * math.cos(a), speed * math.sin(a))
                got = model.rate(*model.stick(*wanted))
                assert close(got[0], wanted[0], 1e-3 * speed + 1e-6), (speed, angle_deg, got)
                assert close(got[1], wanted[1], 1e-3 * speed + 1e-6), (speed, angle_deg, got)


def test_zero_rate_is_centre():
    assert FOOT.stick(0.0, 0.0) == (0.0, 0.0)
    assert FOOT.rate_of_bytes(128, 127) == (0.0, 0.0)


def test_too_fast_saturates_in_direction():
    fx, fy = FOOT.stick(1e6, 1e6 * 0.5)
    assert close(math.hypot(fx, fy), 1.0, 1e-9)
    # Direction is that of the stick-space vector, scaled per axis by the max speeds.
    expected = math.atan2(0.5 / lm.ON_FOOT_MAX_SPEEDS[1], 1 / lm.ON_FOOT_MAX_SPEEDS[0])
    assert close(math.atan2(fy, fx), expected, 1e-9)


def test_fastest_heading_is_scale_times_stock_full_stick():
    """Stock full stick on foot is 0.75 * 1.65 * 170 = 210.4 deg/s; scale 4 gives 4x."""
    stock_full_stick = 0.75 * lm.SENSITIVITY * lm.ON_FOOT_MAX_SPEEDS[0]
    assert close(FOOT.max_rate(), LOOK_SCALE * stock_full_stick, 1e-6), FOOT.max_rate()


if __name__ == "__main__":
    for name, test in sorted(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)

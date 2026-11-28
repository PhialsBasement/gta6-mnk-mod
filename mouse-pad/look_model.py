"""GTA VI's right stick -> camera turn rate, and its inverse.

The game's look path (notes/input_pipeline.md §1-§5, verified live), with the tuning
patches on (slew, look acceleration and axis snapping off):

    stick byte b    -> f = (b - 127.5) / 127, clamped to +-1        (per axis)
    radial deadzone -> t = f_hat * (|f| - dz) / (1 - dz)            (dz 0.01 at slider 0)
    look scale      -> V = t * scale                                (never clamped)
    response curve  -> MAG = min(curve(m), m), m = min(1, |V|)
    turn rate       -> (MAG * S * max_heading * Vx, MAG * S * max_pitch * Vy)  deg/s

Rates here are positive for stick right / stick down.
"""
import bisect
import math

STICK_CENTRE = 127.5
STICK_READ_SCALE = 127.0        # the game divides by 127, not 127.5
DEADZONE = 0.01                 # in-game deadzone slider at 0
SENSITIVITY = 1.65              # in-game sensitivity sliders at maximum
INVERSE_STEPS = 4096            # table resolution for inverting the curve below |V| = 1


def segment_curve(segments, m):
    """The game's piecewise curve: segments of (outStart, inStart, inEnd, outEnd, exp)."""
    for out_start, in_start, in_end, out_end, exp in segments:
        if in_end < m:
            continue
        span = in_end - in_start
        x = (m - in_start) / span if span > 0 else 1.0
        return min(1.0, max(0.0, out_start + max(out_end - out_start, 0.0) * max(x, 0.0) ** exp))
    return segments[-1][3]


# Response curve "set1" (read live from the tuning block at 0xB169068 + 336).
ON_FOOT_CURVE = [(0.0, 0.0, 0.9, 0.7, 2.0), (0.7, 0.9, 1.0, 0.75, 0.5)]    # slot +168
AIM_CURVE = [(0.0, 0.0, 1.0, 0.6, 1.25)]                                     # slot +8, free aim
ON_FOOT_MAX_SPEEDS = (170.0, 108.0)     # MaxHeadingSpeed, MaxPitchSpeed (deg/s)
AIM_MAX_SPEEDS = (216.0, 138.0)


class LookModel:
    def __init__(self, curve, max_speeds, scale, sensitivity=SENSITIVITY, deadzone=DEADZONE):
        self.curve = curve
        self.gain = (sensitivity * max_speeds[0], sensitivity * max_speeds[1])
        self.scale = scale
        self.deadzone = deadzone
        self.mag_at_1 = self._mag(1.0)
        # g(r) = r * MAG(r) for r in [0, 1]: monotone, inverted by table lookup.
        self._r = [i / INVERSE_STEPS for i in range(INVERSE_STEPS + 1)]
        self._g = [r * self._mag(r) for r in self._r]

    def _mag(self, m):
        return min(segment_curve(self.curve, m), m)

    def rate(self, fx, fy):
        """Turn rate (deg/s) for the stick floats the game reads."""
        f = math.hypot(fx, fy)
        if f <= self.deadzone:
            return 0.0, 0.0
        t = min(1.0, (f - self.deadzone) / (1 - self.deadzone))
        k = t * self.scale / f                       # V = (fx, fy) * k
        vx, vy = fx * k, fy * k
        mag = self._mag(min(1.0, math.hypot(vx, vy)))
        return mag * self.gain[0] * vx, mag * self.gain[1] * vy

    def rate_of_bytes(self, bx, by):
        return self.rate(*(max(-1.0, min(1.0, (b - STICK_CENTRE) / STICK_READ_SCALE)) for b in (bx, by)))

    def stick(self, rate_h, rate_p):
        """Stick floats (as the game reads them) for a turn rate; capped at full stick."""
        wx, wy = rate_h / self.gain[0], rate_p / self.gain[1]
        w = math.hypot(wx, wy)
        if w == 0:
            return 0.0, 0.0
        if w >= self.mag_at_1:
            v = min(w / self.mag_at_1, self.scale)   # linear region
        else:
            i = bisect.bisect_left(self._g, w)
            g0, g1 = self._g[i - 1], self._g[i]
            v = self._r[i - 1] + (self._r[i] - self._r[i - 1]) * (w - g0) / (g1 - g0)
        f = self.deadzone + (1 - self.deadzone) * v / self.scale
        return f * wx / w, f * wy / w

    def max_rate(self):
        """Fastest heading turn (deg/s): full stick, straight across."""
        return self.rate(1.0, 0.0)[0]

"""Mouse counts in, right-stick bytes out, so the camera turns exactly as far as the mouse.

The game reads the stick once per frame at a phase we cannot see. So the stick always
shows the mouse's average rate over the last game frame (30 fps stock, shorter with the
frame-rate unlock): whichever moment
the game reads it, it gets one frame's worth of motion, and consecutive reads cover the
mouse's path with no gaps and no double counting. look_model turns that rate into stick
floats. Each is rounded to the byte below or above at random, weighted so the expected
turn rate is the wanted one (the curve bends, so weighting the stick value would not
be): each read is unbiased on its own and cannot fall into step with the game's frames.
"""
import collections
import math
import random

import look_model

GAME_FRAME_S = 1 / 30           # the game's stock frame time (dt at 0xE76885C)
COUNT_SPAN_S = 0.001            # counts in one step are spread over this much time
CENTRE_BYTE = 128               # reads as zero (inside the deadzone)


def decode(byte):
    """The stick float the game reads for a byte."""
    return max(-1.0, min(1.0, (byte - look_model.STICK_CENTRE) / look_model.STICK_READ_SCALE))


def pick_byte(f, rate_with, wanted, rng):
    """The byte below or above f, chosen so that the expected turn rate is `wanted`.
    rate_with(byte) is the turn rate on this axis with this axis set to byte."""
    low = max(0, min(254, math.floor(look_model.STICK_CENTRE + look_model.STICK_READ_SCALE * f)))
    rate_low, rate_high = rate_with(low), rate_with(low + 1)
    if rate_high == rate_low:
        p_high = 0.5
    else:
        p_high = min(1.0, max(0.0, (wanted - rate_low) / (rate_high - rate_low)))
    return low + (rng.random() < p_high)


class LookSender:
    def __init__(self, models, rng=None):
        self.models = models                    # mode name -> LookModel
        self.rng = rng or random.Random()
        self.total = (0, 0)                     # counts so far
        self.points = collections.deque()       # (time, total x, total y), oldest first

    def _record(self, now, dx, dy):
        if not self.points or self.points[-1][0] < now - COUNT_SPAN_S:
            self.points.append((now - COUNT_SPAN_S, *self.total))   # motion starts here
        self.total = (self.total[0] + dx, self.total[1] + dy)
        self.points.append((now, *self.total))

    def _total_at(self, t):
        """Counts so far at time t, assuming even motion between recorded points."""
        (t0, x0, y0), (t1, x1, y1) = self.points[0], self.points[1]
        if t <= t0:
            return x0, y0
        k = (t - t0) / (t1 - t0)
        return x0 + k * (x1 - x0), y0 + k * (y1 - y0)

    def step(self, now, dx, dy, deg_per_count, mode, frame_s=GAME_FRAME_S):
        """Stick bytes (x, y) for this moment; dx, dy are the counts since the last step,
        frame_s the game's current frame time."""
        if dx or dy:
            self._record(now, dx, dy)
        start = now - frame_s
        while len(self.points) >= 2 and self.points[1][0] <= start:
            self.points.popleft()
        if len(self.points) < 2:
            self.points.clear()                 # no motion within the last frame
            return CENTRE_BYTE, CENTRE_BYTE
        start_x, start_y = self._total_at(start)
        rate_h = deg_per_count * (self.total[0] - start_x) / frame_s
        rate_p = deg_per_count * (self.total[1] - start_y) / frame_s
        model = self.models[mode]
        fx, fy = model.stick(rate_h, rate_p)
        bx = pick_byte(fx, lambda b: model.rate(decode(b), fy)[0], rate_h, self.rng)
        by = pick_byte(fy, lambda b: model.rate(fx, decode(b))[1], rate_p, self.rng)
        return bx, by

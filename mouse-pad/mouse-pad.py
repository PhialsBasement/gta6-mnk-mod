#!/usr/bin/env python3
"""Keyboard and mouse to a virtual DualSense (uhid) for chiaki-ng, GTA VI.

One global layout: every key is one controller button, always.
W, S and left click follow the vehicle state, read from the game's
memory through ps5repl (gta_gamestate.py). While that is unavailable
it is guessed from the DualSense trigger effects the PS5 sends (same
rules as ConsoleMouse).

F1-F4 and F6-F9 toggle the cheats in gta_cheats.py (CHEAT_KEYS order);
cheats and F10 show a PS5 notification.

Keys follow GTA V's PC defaults wherever GTA VI has the same action.
F10 toggles control (grabs keyboard and mouse). Ctrl+Alt+Backspace
always releases. Hold X for gentle input. [ / ] make the mouse slower /
faster by 10% and print the --speed to keep.

Usage: mouse-pad.py [--speed 4000] [--deadzone 0.12] [--invert-y]
"""
import argparse
import json
import math
import os
import selectors
import struct
import time

import evdev
from evdev import ecodes as e

# 1 ms so each held stick value ends within 1 ms of a full game frame.
TICK = 0.001
# Owed mouse counts below this wait for more motion instead of moving the stick.
MIN_COUNTS = 0.5
# The DualSense stick is one byte; the PS5 reads byte b as (b - 127.5) / 127, so the two
# centre bytes are +-0.004 (lost in the game's deadzone) and other bytes 1/127 apart.
STICK_CENTRE = 127.5
STICK_SEND_SCALE = 127.5   # byte = round(STICK_CENTRE + value * this), as DualSense.send
STICK_READ_SCALE = 127.0   # what the PS5 divides by
# Leftover below one byte is dropped once the mouse has rested this long (s).
DITHER_IDLE_S = 0.5


def stick_byte(value):
    """The byte DualSense.send puts on the wire for a stick value."""
    return max(0, min(255, int(STICK_CENTRE + value * STICK_SEND_SCALE + 0.5)))


def stick_seen(byte):
    """What the game gets for a byte; the two centre bytes count as zero."""
    if abs(byte - STICK_CENTRE) < 1:
        return 0.0
    return (byte - STICK_CENTRE) / STICK_READ_SCALE
ZOOM_PULSE = 0.15
STATE_FILE = os.path.expanduser("~/.cache/mouse-pad-vehicle")

# Logical pad controls (independent of the DualSense wire format).
CROSS, CIRCLE, SQUARE, TRIANGLE = "cross", "circle", "square", "triangle"
L1, R1, L3, R3 = "l1", "r1", "l3", "r3"
OPTIONS, CREATE, PS, TOUCH = "options", "create", "ps", "touch"


def B(*names):
    return ("btn",) + names


def T(which):
    return ("trig", which)


def H(x, y):
    return ("hat", x, y)


def LS(x, y):
    return ("ls", x, y)


def RS(x, y):
    return ("rs", x, y)


R2, L2 = T("r2"), T("l2")
UP, DOWN, LEFT, RIGHT = H(0, -1), H(0, 1), H(-1, 0), H(1, 0)

GLOBAL = {
    # Move (left stick); numpad doubles as a flight stick.
    e.KEY_W: LS(0, -1), e.KEY_S: LS(0, 1), e.KEY_A: LS(-1, 0), e.KEY_D: LS(1, 0),
    e.KEY_KP8: LS(0, -1), e.KEY_KP5: LS(0, 1), e.KEY_KP2: LS(0, 1),
    e.KEY_KP4: LS(-1, 0), e.KEY_KP6: LS(1, 0),
    e.KEY_KP7: B(SQUARE), e.KEY_KP9: B(CIRCLE),      # yaw
    e.KEY_KP1: LEFT, e.KEY_KP3: RIGHT,
    e.KEY_KP0: B(R1),                                # fire aircraft/vehicle weapon
    # Look keys (right stick) for minigames; the mouse is the real look.
    e.KEY_I: RS(0, -1), e.KEY_K: RS(0, 1), e.KEY_J: RS(-1, 0), e.KEY_L: RS(1, 0),
    # Mouse.
    e.BTN_LEFT: R2, e.BTN_RIGHT: L2, e.BTN_MIDDLE: UP,
    e.BTN_SIDE: B(SQUARE), e.BTN_EXTRA: LEFT,
    # Face buttons.
    e.KEY_SPACE: B(CROSS), e.KEY_ENTER: B(CROSS),
    e.KEY_LEFTCTRL: B(CIRCLE), e.KEY_H: B(CIRCLE), e.KEY_BACKSPACE: B(CIRCLE),
    e.KEY_R: B(SQUARE), e.KEY_T: B(SQUARE),
    e.KEY_E: B(TRIANGLE), e.KEY_F: B(TRIANGLE),
    # Shoulders and sticks.
    e.KEY_TAB: B(L1), e.KEY_PAGEUP: B(L1),
    e.KEY_Q: B(R1), e.KEY_PAGEDOWN: B(R1),
    e.KEY_LEFTSHIFT: B(L3), e.KEY_C: B(R3),
    e.KEY_CAPSLOCK: B(L3, R3),                       # Focus (V: ability)
    # D-pad: same job everywhere in GTA VI.
    e.KEY_UP: UP, e.KEY_DOWN: DOWN, e.KEY_LEFT: LEFT, e.KEY_RIGHT: RIGHT,
    e.KEY_G: RIGHT, e.KEY_Z: DOWN, e.KEY_B: LEFT,
    e.KEY_LEFTALT: RIGHT,                            # V: character wheel
    e.KEY_COMMA: LEFT, e.KEY_DOT: LEFT,              # V: radio
    # System.
    e.KEY_M: B(TOUCH), e.KEY_V: B(TOUCH),
    e.KEY_ESC: B(OPTIONS), e.KEY_P: B(OPTIONS),
    e.KEY_F12: B(CREATE), e.KEY_F5: B(PS),
    "wheel_up": UP, "wheel_down": DOWN,
}
# GTA V PC vehicle keys, mapped onto GTA VI's vehicle buttons.
VEHICLE = {
    e.KEY_W: R2, e.KEY_S: L2, e.BTN_LEFT: B(R1),
    e.KEY_G: B(L3),                                  # horn / landing gear
    e.KEY_Q: LEFT,                                   # hold: radio menu
    e.KEY_E: RIGHT,                                  # VTOL / hook
    e.KEY_LEFTSHIFT: LS(0, -1), e.KEY_LEFTCTRL: LS(0, 1),  # bike lean
}
GENTLE = e.KEY_X
# Cheat toggles, in gta_cheats.load_cheats() order (F5 is PS, F10 control, F12 Create).
CHEAT_KEYS = [e.KEY_F1, e.KEY_F2, e.KEY_F3, e.KEY_F4, e.KEY_F6, e.KEY_F7, e.KEY_F8, e.KEY_F9]
# [ slower, ] faster: each press scales --speed by this factor.
SENS_SLOWER, SENS_FASTER = e.KEY_LEFTBRACE, e.KEY_RIGHTBRACE
SENS_STEP = 1.1

# GTA VI trigger-effect signatures, from the ConsoleMouse profile.
FEEDBACK_STATES = [
    ("vehicle_seat", [{"r2": "05:80"}, {"l2": ["05:80", "05:c0"]},
                      {"l2": "05", "r2": "21:ff03"}]),
    ("vehicle_entry", [{"l2": "21:ff03", "r2": "21:ff03"}]),
    ("weapon_on_foot", [{"r2": "25:44"}]),
]

# ---- DualSense over uhid --------------------------------------------------
UHID_DESTROY, UHID_OUTPUT, UHID_GET_REPORT = 1, 6, 9
UHID_GET_REPORT_REPLY, UHID_CREATE2, UHID_INPUT2 = 10, 11, 12
UHID_SET_REPORT, UHID_SET_REPORT_REPLY = 13, 14
UHID_EVENT_SIZE = 4380
MAC = bytes([0x01, 0x70, 0x6d, 0x00, 0x00, 0x02])   # little-endian

DESCRIPTOR = bytes([
    0x05, 0x01, 0x09, 0x05, 0xA1, 0x01,              # Generic Desktop, Game Pad
    0x06, 0x00, 0xFF, 0x15, 0x00, 0x26, 0xFF, 0x00, 0x75, 0x08,
    0x85, 0x01, 0x09, 0x20, 0x95, 0x3F, 0x81, 0x02,  # input 0x01, 63 B
    0x85, 0x02, 0x09, 0x21, 0x95, 0x2F, 0x91, 0x02,  # output 0x02, 47 B
    0x85, 0x05, 0x09, 0x22, 0x95, 0x28, 0xB1, 0x02,  # calibration, 40 B
    0x85, 0x09, 0x09, 0x23, 0x95, 0x13, 0xB1, 0x02,  # pairing info, 19 B
    0x85, 0x20, 0x09, 0x24, 0x95, 0x3F, 0xB1, 0x02,  # firmware info, 63 B
    0xC0,
])
HAT = {(0, -1): 0, (1, -1): 1, (1, 0): 2, (1, 1): 3,
       (0, 1): 4, (-1, 1): 5, (-1, 0): 6, (-1, -1): 7, (0, 0): 8}
BIT = {SQUARE: (8, 0x10), CROSS: (8, 0x20), CIRCLE: (8, 0x40), TRIANGLE: (8, 0x80),
       L1: (9, 0x01), R1: (9, 0x02), CREATE: (9, 0x10), OPTIONS: (9, 0x20),
       L3: (9, 0x40), R3: (9, 0x80), PS: (10, 0x01), TOUCH: (10, 0x02)}


def feature_report(rnum):
    if rnum == 0x05:
        vals = [0, 0, 0, 8800, -8800, 8800, -8800, 8800, -8800,
                540, 540, 8192, -8192, 8192, -8192, 8192, -8192]
        return bytes([0x05]) + struct.pack("<17h", *vals) + bytes(6)
    if rnum == 0x09:
        return bytes([0x09]) + MAC + bytes(13)
    if rnum == 0x20:
        buf = bytearray(64)
        buf[0] = 0x20
        struct.pack_into("<IIH", buf, 24, 0x00000615, 0x0110002A, 0)
        struct.pack_into("<H", buf, 44, 0x0630)
        return bytes(buf)
    return bytes([rnum]) + bytes(63)


class DualSense:
    def __init__(self):
        self.fd = os.open("/dev/uhid", os.O_RDWR | os.O_CLOEXEC)
        hdr = struct.pack("<I128s64s64sHHIIII", UHID_CREATE2,
                          b"mouse-pad DualSense", b"mouse-pad", b"02:00:00:6d:70:01",
                          len(DESCRIPTOR), 0x03, 0x054C, 0x0CE6, 0x0100, 0)
        os.write(self.fd, hdr + DESCRIPTOR)
        self.seq = 0
        self.effects = {"r2": (0, b""), "l2": (0, b"")}
        self.effects_changed = False

    def send(self, lx, ly, rx, ry, l2, r2, btns, hat):
        rep = bytearray(64)
        rep[0] = 0x01
        # Full deflection reaches 0 and 255, like a real stick.
        to8 = lambda v: max(0, min(255, int(127.5 + v * 127.5 + 0.5)))
        rep[1], rep[2], rep[3], rep[4] = to8(lx), to8(ly), to8(rx), to8(ry)
        rep[5], rep[6] = l2, r2
        self.seq = (self.seq + 1) & 0xFF
        rep[7] = self.seq
        rep[8] = HAT[hat]
        if l2:
            rep[9] |= 0x04
        if r2:
            rep[9] |= 0x08
        for name in btns:
            idx, bit = BIT[name]
            rep[idx] |= bit
        touching = TOUCH in btns
        # Touch point 1: bit 7 set means no finger on the pad.
        rep[33] = 0x01 if touching else 0x81
        x, y = 960, 540
        rep[34], rep[35], rep[36] = x & 0xFF, (x >> 8) | ((y & 0x0F) << 4), y >> 4
        rep[37] = 0x82
        rep[53] = 0x0A
        os.write(self.fd, struct.pack("<IH", UHID_INPUT2, len(rep)) + bytes(rep))

    def handle(self):
        """Service one uhid event; return a log line or None."""
        buf = os.read(self.fd, UHID_EVENT_SIZE)
        kind = struct.unpack_from("<I", buf)[0]
        if kind == UHID_GET_REPORT:
            rid, rnum = struct.unpack_from("<IB", buf, 4)
            data = feature_report(rnum)
            os.write(self.fd, struct.pack("<IIHH", UHID_GET_REPORT_REPLY,
                                          rid, 0, len(data)) + data)
        elif kind == UHID_SET_REPORT:
            rid = struct.unpack_from("<I", buf, 4)[0]
            os.write(self.fd, struct.pack("<IIH", UHID_SET_REPORT_REPLY, rid, 0))
        elif kind == UHID_OUTPUT:
            size = struct.unpack_from("<H", buf, 4 + 4096)[0]
            out = buf[4:4 + size]
            if len(out) >= 33 and out[0] == 0x02:
                return self._effects(out)
        return None

    def _effects(self, out):
        flags = out[1]
        changed = []
        if flags & 0x04:
            changed.append(("r2", out[11], bytes(out[12:22])))
        if flags & 0x08:
            changed.append(("l2", out[22], bytes(out[23:33])))
        msg = []
        for name, mode, data in changed:
            if self.effects[name] != (mode, data):
                self.effects[name] = (mode, data)
                self.effects_changed = True
                msg.append(f"{name}={mode:02x}:{data.hex()}")
        return "trigger effect " + " ".join(msg) if msg else None

    def close(self):
        try:
            os.write(self.fd, struct.pack("<I", UHID_DESTROY))
        finally:
            os.close(self.fd)


def feedback_state(effects):
    def match(spec, eff):
        mode, data = eff
        want_mode, _, want_data = spec.partition(":")
        return mode == int(want_mode, 16) and data.hex().startswith(want_data)

    for name, conds in FEEDBACK_STATES:
        for cond in conds:
            ok = True
            for trig, specs in cond.items():
                specs = specs if isinstance(specs, list) else [specs]
                if not any(match(s, effects[trig]) for s in specs):
                    ok = False
            if ok:
                return name
    return "other"


# ---- input devices --------------------------------------------------------
def classify(path):
    """Open path; return (dev, 'kbd'|'mouse') or None."""
    try:
        dev = evdev.InputDevice(path)
    except OSError:
        return None
    if dev.name.startswith("mouse-pad"):
        dev.close()
        return None
    caps = dev.capabilities()
    keys = caps.get(e.EV_KEY, [])
    rel = caps.get(e.EV_REL, [])
    if e.REL_X in rel and e.BTN_LEFT in keys:
        return dev, "mouse"
    if e.KEY_F10 in keys and e.KEY_SPACE in keys:
        return dev, "kbd"
    dev.close()
    return None


class Axis:
    """Mouse distance in, the same camera distance out every time.

    The game reads the stick once per frame, and any span exactly one
    frame long contains exactly one read. So each stick value is held
    for one frame and pays off one frame's worth of the counts owed.
    `speed` counts/s = full stick. Excess beyond full stick is dropped
    after `carry` frames, so a flick never keeps going on its own.
    """

    def __init__(self):
        self.owed = 0.0
        self.d = 0.0
        self.hold_until = 0.0
        self.out = 0.0       # stick value held for the current frame, a whole step
        self.residue = 0.0   # rounding left over from earlier frames, sent later
        self.last_motion = 0.0

    def step(self, counts, now, a, speed):
        self.owed += counts
        if now < self.hold_until:
            return self.out
        # Back-to-back holds keep the frame cadence; after a pause, start now.
        start = self.hold_until if now - self.hold_until < TICK else now
        self.d = 0.0
        if abs(self.owed) >= MIN_COUNTS:
            self.d = max(-1.0, min(1.0, self.owed / (speed * a.frame)))
            self.owed -= self.d * speed * a.frame
            cap = speed * a.frame * a.carry
            self.owed = max(-cap, min(cap, self.owed))
        want = self.stick(a)
        if not want and abs(self.residue) < 1 / STICK_READ_SCALE:
            # Too little for one byte: keep it for the next motion unless the mouse rests.
            if now - self.last_motion > DITHER_IDLE_S:
                self.residue = 0.0
            self.out = 0.0
            return 0.0
        self.last_motion = now
        self.out = self.dither(want)
        self.hold_until = start + a.frame
        return self.out

    def stick(self, a):
        if not self.d:
            return 0.0
        mag = stick_for(abs(self.d), a)
        return mag if self.d > 0 else -mag

    def dither(self, want):
        """Stick value for the byte nearest to want, carrying what the game will not
        see (rounding, centre bytes) into later frames."""
        total = want + self.residue
        byte = stick_byte(total)
        self.residue = total - stick_seen(byte)
        return (byte - STICK_CENTRE) / STICK_SEND_SCALE


CURVE_FILE = os.path.expanduser("~/.config/mouse-pad-curve.json")


def load_curve():
    """Measured (turn, stick) pairs from mouse-pad-calibrate.py."""
    try:
        with open(CURVE_FILE) as fh:
            c = json.load(fh)
    except (OSError, ValueError):
        return None
    pts, best = [(0.0, 0.0)], 0.0
    for s, t in zip(c["stick"], c["turn"]):
        if best == 0.0 and t < 0.01:
            pts[0] = (0.0, s)  # still inside the game's deadzone
        elif t > best + 1e-3:
            best = t
            pts.append((t, s))
    return pts if best > 0.5 else None


def stick_for(x, a):
    """Stick value that makes the game turn at fraction x of max."""
    if a.lut:
        pts = a.lut
        for (t0, s0), (t1, s1) in zip(pts, pts[1:]):
            if x <= t1:
                return s0 + (s1 - s0) * (x - t0) / (t1 - t0)
        return 1.0
    # No measurement: undo a power curve, then skip the deadzone.
    return a.deadzone + (1 - a.deadzone) * x ** (1 / a.curve)


def unit(x, y):
    """Clamp to the unit circle so diagonals are not faster."""
    x, y = max(-1, min(1, x)), max(-1, min(1, y))
    n = math.hypot(x, y)
    return (x / n, y / n) if n > 1 else (x, y)


class Bridge:
    def __init__(self, args):
        self.args = args
        self.devs = {}  # path -> (dev, kind)
        self.sel = selectors.DefaultSelector()
        self.ds = DualSense()
        self.sel.register(self.ds.fd, selectors.EVENT_READ, "uhid")
        self.active = False
        # Survive bridge restarts while sitting in a vehicle.
        self.vehicle = os.path.exists(STATE_FILE)
        self.held = set()
        self.pulses = {}
        self.ax, self.ay = Axis(), Axis()
        self.dx = self.dy = 0
        self.fb_state, self.fb_since = "other", time.monotonic()
        self.last_triangle = -1e9
        self.exit_at = None
        self.left_at = -1e9
        # Imported here: mouse-pad-calibrate.py loads this file for DualSense only.
        from gta_gamestate import GameState
        from gta_cheats import Actions
        self.game = GameState(args.look_scale)
        self.actions = Actions()
        self.game_error = ""
        self.game_patches = ""
        self.recompute()

    # -- state ---------------------------------------------------------------
    def driving(self):
        return self.vehicle

    def spec(self, code):
        if code in VEHICLE and self.driving():
            return VEHICLE[code]
        return GLOBAL.get(code)

    def recompute(self):
        gentle = GENTLE in self.held
        btns, trig = set(), {"l2": 0, "r2": 0}
        hx = hy = lx = ly = rx = ry = 0
        for code in list(self.held) + list(self.pulses):
            s = self.spec(code)
            if not s:
                continue
            kind = s[0]
            if kind == "btn":
                btns.update(s[1:])
            elif kind == "trig":
                soft = gentle and code in (e.KEY_W, e.KEY_S)
                trig[s[1]] = max(trig[s[1]], 128 if soft else 255)
            elif kind == "hat":
                hx, hy = hx + s[1], hy + s[2]
            elif kind == "ls":
                lx, ly = lx + s[1], ly + s[2]
            else:
                rx, ry = rx + s[1], ry + s[2]
        lx, ly = unit(lx, ly)
        if gentle:
            lx, ly = lx * 0.5, ly * 0.5
        clamp = lambda v: max(-1, min(1, v))
        hat = (clamp(hx), clamp(hy))
        self.out = (lx, ly, trig["l2"], trig["r2"], btns, hat, unit(rx, ry))

    def set_vehicle(self, on, why):
        self.exit_at = None
        if not on:
            self.left_at = time.monotonic()
        if on != self.vehicle:
            self.vehicle = on
            try:
                if on:
                    open(STATE_FILE, "w").close()
                else:
                    os.remove(STATE_FILE)
            except OSError:
                pass
            self.recompute()
            print("mode:", "VEHICLE" if on else "on foot", f"({why})", flush=True)

    def follow_game(self):
        """Vehicle state from game memory; False while it is unknown."""
        game = self.game
        if game.error != self.game_error:
            self.game_error = game.error
            print("game state:", game.error or "reading vehicle state from game memory", flush=True)
        if game.patches != self.game_patches:
            self.game_patches = game.patches
            print("look patches:", game.patches, flush=True)
        if game.vehicle is None:
            return False
        if game.vehicle != self.vehicle:
            self.set_vehicle(game.vehicle, "game memory")
        return True

    def watch_feedback(self, now):
        """Vehicle state from trigger effects, like ConsoleMouse's seat watch."""
        if self.follow_game():
            return
        if self.ds.effects_changed:
            self.ds.effects_changed = False
            state = feedback_state(self.ds.effects)
            if state != self.fb_state:
                self.fb_state, self.fb_since = state, now
                self.recompute()
                print("feedback:", state, flush=True)
        held_for = now - self.fb_since
        since_tri = now - self.last_triangle
        st = self.fb_state
        fresh = self.fb_since > self.left_at  # effect set after we got out
        if not self.vehicle and fresh and st == "vehicle_seat":
            if held_for >= (0.3 if since_tri < 10 else 0.7):
                self.set_vehicle(True, "game says seated")
        elif not self.vehicle and fresh and st == "vehicle_entry":
            if since_tri < 10 and held_for >= 0.3:
                self.set_vehicle(True, "got in")
        elif self.vehicle:
            if st == "weapon_on_foot" and held_for >= 1.0 and fresh:
                self.set_vehicle(False, "weapon on foot")
            elif self.exit_at is not None and now >= self.exit_at:
                self.set_vehicle(False, "got out")

    def set_active(self, on):
        self.active = on
        for dev, _ in list(self.devs.values()):
            try:
                dev.grab() if on else dev.ungrab()
            except OSError:
                pass
        self.held.clear()
        self.pulses.clear()
        self.recompute()
        mode = "VEHICLE" if self.vehicle else "on foot"
        print("control", "ON" if on else "off", "| mode:", mode, flush=True)
        self.actions.notify("mouse-pad: control %s" % ("ON" if on else "OFF"))

    # -- input ---------------------------------------------------------------
    def on_key(self, code, down):
        if down and code == e.KEY_F10:
            self.set_active(not self.active)
            return
        if not self.active:
            return
        if down and code == e.KEY_BACKSPACE and {e.KEY_LEFTCTRL, e.KEY_LEFTALT} <= self.held:
            self.set_active(False)
            return
        (self.held.add if down else self.held.discard)(code)
        if down and self.spec(code) == B(TRIANGLE):
            self.last_triangle = time.monotonic()
            if self.vehicle and self.exit_at is None:
                # Triangle in a vehicle is always "get out".
                self.exit_at = self.last_triangle + 1.0
        if down and code in (SENS_SLOWER, SENS_FASTER):
            # Higher --speed = more mouse travel for full stick = slower camera.
            self.args.speed *= SENS_STEP if code == SENS_SLOWER else 1 / SENS_STEP
            print("mouse speed: --speed %.0f" % self.args.speed, flush=True)
        if down and code in CHEAT_KEYS:
            self.actions.toggle(CHEAT_KEYS.index(code))
        self.recompute()

    def on_mouse(self, ev):
        if ev.type == e.EV_REL and ev.code == e.REL_X:
            self.dx += ev.value
        elif ev.type == e.EV_REL and ev.code == e.REL_Y:
            self.dy += ev.value
        elif ev.type == e.EV_REL and ev.code == e.REL_WHEEL and ev.value:
            # Wheel zooms the scope, only while aiming.
            if e.BTN_RIGHT in self.held:
                name = "wheel_up" if ev.value > 0 else "wheel_down"
                self.pulses[name] = time.monotonic() + ZOOM_PULSE
                self.recompute()
        elif ev.type == e.EV_KEY and ev.value != 2:
            (self.held.add if ev.value else self.held.discard)(ev.code)
            self.recompute()

    def tick(self):
        now = time.monotonic()
        expired = [k for k, t in self.pulses.items() if t <= now]
        for k in expired:
            del self.pulses[k]
        if expired:
            self.recompute()
        self.watch_feedback(now)
        a = self.args
        on = self.active
        dx = self.dx if on else 0
        dy = (-self.dy if a.invert_y else self.dy) if on else 0
        self.dx = self.dy = 0
        # GTA VI turns 360 deg/s across, 288 (aiming 120) up/down.
        aiming = e.BTN_RIGHT in self.held and not self.vehicle
        vy = (120 if aiming else 288) / 360
        rx = self.ax.step(dx, now, a, a.speed)
        ry = self.ay.step(dy, now, a, a.speed * vy)
        lx, ly, l2, r2, btns, hat, (kx, ky) = self.out
        if kx or ky:
            rx, ry = kx, ky
        self.ds.send(lx, ly, rx, ry, l2, r2, btns, hat)

    # -- devices -------------------------------------------------------------
    def scan(self):
        """Pick up new keyboards/mice, e.g. Sunshine's on connect."""
        for path in evdev.list_devices():
            if path in self.devs:
                continue
            found = classify(path)
            if not found:
                continue
            dev, kind = found
            self.devs[path] = found
            self.sel.register(dev, selectors.EVENT_READ, path)
            if self.active:
                try:
                    dev.grab()
                except OSError:
                    pass
            print(f"{kind}: {path} {dev.name}", flush=True)

    def drop(self, path):
        dev, kind = self.devs.pop(path)
        self.sel.unregister(dev)
        try:
            dev.close()
        except OSError:
            pass
        print(f"{kind} gone: {path}", flush=True)

    def run(self):
        self.scan()
        print("virtual DualSense ready. F10 toggles control, Ctrl+C quits.", flush=True)
        next_tick = time.monotonic()
        next_scan = next_tick + 2
        try:
            while True:
                for key, _ in self.sel.select(max(0, next_tick - time.monotonic())):
                    path = key.data
                    if path == "uhid":
                        msg = self.ds.handle()
                        if msg:
                            print(msg, flush=True)
                        continue
                    try:
                        events = list(key.fileobj.read())
                    except OSError:
                        self.drop(path)
                        continue
                    kind = self.devs[path][1]
                    for ev in events:
                        if kind == "kbd":
                            if ev.type == e.EV_KEY and ev.value != 2:
                                self.on_key(ev.code, ev.value == 1)
                        elif self.active:
                            self.on_mouse(ev)
                now = time.monotonic()
                if now >= next_scan:
                    next_scan = now + 2
                    self.scan()
                if now >= next_tick:
                    next_tick = max(next_tick + TICK, now - TICK)
                    self.tick()
        except KeyboardInterrupt:
            pass
        finally:
            if self.active:
                self.set_active(False)
            self.game.close()
            self.actions.close()
            self.ds.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--speed", type=float, default=4000,
                    help="mouse counts/s for full stick (lower = faster)")
    ap.add_argument("--deadzone", type=float, default=0.18)
    ap.add_argument("--invert-y", action="store_true")
    ap.add_argument("--frame", type=float, default=1 / 30,
                    help="game frame time in s; must match the game (1/60 for 60 fps)")
    ap.add_argument("--curve", type=float, default=1.0,
                    help="game stick curve exponent (try 1.5 to 2)")
    ap.add_argument("--carry", type=float, default=1.0,
                    help="frames of over-fast flick kept (0 = drop)")
    ap.add_argument("--look-scale", type=float, default=4.0,
                    help="GTA look patches: look values x this past the old full stick "
                         "(0 = leave the game unpatched)")
    args = ap.parse_args()
    args.lut = load_curve()
    print("aim curve:", f"measured ({CURVE_FILE})" if args.lut
          else f"deadzone {args.deadzone}, curve {args.curve}", flush=True)
    Bridge(args).run()


if __name__ == "__main__":
    main()

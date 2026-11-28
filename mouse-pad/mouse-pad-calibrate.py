#!/usr/bin/env python3
"""Measure how GTA VI turns the camera for each right-stick value.

Holds the virtual DualSense's right stick at fixed values, watches the
screen through the screen-share portal, and measures how fast the
picture pans. Writes ~/.config/mouse-pad-curve.json, which mouse-pad.py
uses to make mouse movement 1:1.

Stop mouse-pad.py first. Stand on foot in an open, detailed area
(buildings, trees), weapon holstered, chiaki-ng fullscreen.
"""
import json
import os
import runpy
import sys
import time

import numpy as np
import gi
gi.require_version("Gst", "1.0")
gi.require_version("GstApp", "1.0")
from gi.repository import Gio, GLib, Gst  # noqa: E402

BRIDGE = os.path.join(os.path.dirname(os.path.realpath(__file__)), "mouse-pad.py")
OUT = os.path.expanduser("~/.config/mouse-pad-curve.json")
TOKEN = os.path.expanduser("~/.config/mouse-pad-share-token")
LEVELS = [0.04, 0.08, 0.12, 0.16, 0.20, 0.24, 0.28, 0.32, 0.36,
          0.40, 0.50, 0.60, 0.70, 0.80, 0.90, 1.00]
HOLD = 1.3      # seconds per direction
SETTLE = 0.6    # ignore the start of each hold (game ramp)
W, H = 640, 360

PORTAL = "org.freedesktop.portal.Desktop"
OBJ = "/org/freedesktop/portal/desktop"


class Portal:
    """Minimal xdg ScreenCast portal client: returns (fd, node)."""

    def __init__(self, loop):
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.loop = loop
        self.sender = self.bus.get_unique_name()[1:].replace(".", "_")
        self.n = 0

    def _request(self, method, args):
        self.n += 1
        token = f"mousepad{os.getpid()}_{self.n}"
        path = f"{OBJ}/request/{self.sender}/{token}"
        result = {}

        def on_resp(_c, _s, _p, _i, _sig, params):
            code, res = params.unpack()
            result["code"], result["res"] = code, res
            self.loop.quit()

        sub = self.bus.signal_subscribe(PORTAL, "org.freedesktop.portal.Request",
                                        "Response", path, None,
                                        Gio.DBusSignalFlags.NO_MATCH_RULE, on_resp)
        args[-1]["handle_token"] = GLib.Variant("s", token)
        self.bus.call_sync(PORTAL, OBJ, "org.freedesktop.portal.ScreenCast", method,
                           GLib.Variant(*self._sig(method, args)), None,
                           Gio.DBusCallFlags.NONE, -1, None)
        self.loop.run()
        self.bus.signal_unsubscribe(sub)
        if result.get("code") != 0:
            sys.exit(f"screen share {method} was cancelled or failed")
        return result["res"]

    @staticmethod
    def _sig(method, args):
        sigs = {"CreateSession": "(a{sv})", "SelectSources": "(oa{sv})",
                "Start": "(osa{sv})"}
        return sigs[method], tuple(args)

    def open(self):
        res = self._request("CreateSession", [{
            "session_handle_token": GLib.Variant("s", f"mousepad{os.getpid()}")}])
        session = res["session_handle"]
        opts = {
            # 2 = window, 1 = monitor: offer both, pick chiaki-ng's window.
            "types": GLib.Variant("u", 3), "multiple": GLib.Variant("b", False),
            "persist_mode": GLib.Variant("u", 2)}  # remember the choice
        try:
            with open(TOKEN) as fh:
                opts["restore_token"] = GLib.Variant("s", fh.read().strip())
        except OSError:
            pass
        self._request("SelectSources", [session, opts])
        res = self._request("Start", [session, "", {}])
        if "restore_token" in res:
            with open(TOKEN, "w") as fh:
                fh.write(res["restore_token"])
        node = res["streams"][0][0]
        ret, fds = self.bus.call_with_unix_fd_list_sync(
            PORTAL, OBJ, "org.freedesktop.portal.ScreenCast", "OpenPipeWireRemote",
            GLib.Variant("(oa{sv})", (session, {})), None,
            Gio.DBusCallFlags.NONE, -1, None, None)
        fd = fds.get(ret.unpack()[0])
        return fd, node


class Tracker:
    """Phase correlation between frames; logs (time, x shift px)."""

    def __init__(self):
        self.prev = None
        self.log = []
        win = np.outer(np.hanning(int(H * 0.32)), np.hanning(W))
        self.win = win.astype(np.float32)

    def feed(self, frame):
        # Rows 8%-40%: background above the character, no HUD.
        band = frame[int(H * 0.08):int(H * 0.08) + self.win.shape[0]]
        band = band.astype(np.float32)
        band = (band - band.mean()) * self.win
        f = np.fft.rfft2(band)
        now = time.monotonic()
        if self.prev is not None:
            cross = f * np.conj(self.prev)
            cross /= np.abs(cross) + 1e-6
            corr = np.fft.irfft2(cross, s=band.shape)
            iy, ix = np.unravel_index(np.argmax(corr), corr.shape)
            row = corr[iy]
            l, c, r = row[ix - 1], row[ix], row[(ix + 1) % row.size]
            den = l - 2 * c + r
            sub = 0.5 * (l - r) / den if den else 0.0
            dx = ix + sub
            if dx > W / 2:
                dx -= W
            self.log.append((now, dx))
        self.prev = f

    def rate(self, t0, t1):
        pts = [dx for t, dx in self.log if t0 <= t < t1]
        return sum(pts) / (t1 - t0) if pts else 0.0


def node_serial(node):
    """PipeWire wants the object serial, the portal gives the id."""
    import subprocess
    dump = json.loads(subprocess.run(["pw-dump", str(node)], capture_output=True,
                                     text=True, timeout=5).stdout or "[]")
    for obj in dump:
        if obj.get("id") == node:
            return obj["info"]["props"]["object.serial"]
    sys.exit(f"screen-share node {node} not found in PipeWire")


def probe(fd, node, serial, loop):
    """Try every way to open the stream; report which gives frames."""
    import subprocess
    dump = json.loads(subprocess.run(["pw-dump", str(node)], capture_output=True,
                                     text=True, timeout=5).stdout or "[]")
    for obj in dump:
        if obj.get("id") == node:
            p = obj["info"]["props"]
            keys = ("media.class", "node.name", "object.serial", "node.description")
            print("stream node:", node, {k: p.get(k) for k in keys})
    variants = [
        ("portal fd + path(id)", "fd={fd} " + f"path={node}"),
        ("portal fd + target(id)", "fd={fd} " + f"target-object={node}"),
        ("portal fd + target(serial)", "fd={fd} " + f"target-object={serial}"),
        ("portal fd, no target", "fd={fd}"),
        ("session + target(serial)", f"target-object={serial}"),
        ("session + path(id)", f"path={node}"),
    ]
    for name, props in variants:
        # Fresh copy each try: pipewiresrc closes the fd it gets.
        props = props.replace("{fd}", str(os.dup(fd)))
        frames = {"n": 0, "err": None}
        pipe = Gst.parse_launch(
            f"pipewiresrc {props} always-copy=true ! fakesink name=sink "
            "signal-handoffs=true sync=false")
        pipe.get_by_name("sink").connect(
            "handoff", lambda *_: frames.__setitem__("n", frames["n"] + 1))

        def on_msg(_b, msg, fr=frames):
            if msg.type == Gst.MessageType.ERROR:
                fr["err"] = msg.parse_error()[0].message
            return True

        bus = pipe.get_bus()
        bus.add_signal_watch()
        bus.connect("message", on_msg)
        pipe.set_state(Gst.State.PLAYING)
        GLib.timeout_add(2500, loop.quit)
        loop.run()
        pipe.set_state(Gst.State.NULL)
        bus.remove_signal_watch()
        print(f"{name:30s} frames={frames['n']:4d} err={frames['err']}", flush=True)


def main():
    Gst.init(None)
    loop = GLib.MainLoop()
    print("A screen-share dialog will open: pick the chiaki-ng window.")
    # Keep `portal` referenced: dropping it closes the D-Bus link
    # and KDE then ends the share.
    portal = Portal(loop)
    fd, node = portal.open()
    globals()["_portal"] = portal

    # Neither test nor hold mode creates the virtual pad.
    test = "--test-capture" in sys.argv or "--hold" in sys.argv
    ds = None
    if not test:
        ds = runpy.run_path(BRIDGE)["DualSense"]()
        # Answer the kernel's setup requests at once, or input stalls.
        GLib.io_add_watch(ds.fd, GLib.IO_IN, lambda *_: ds.handle() or True)
    tracker = Tracker()

    serial = node_serial(node)
    if "--hold" in sys.argv:
        print(f"sharing: node={node} serial={serial} fd={fd} pid={os.getpid()}",
              flush=True)
        print("holding the share open; Ctrl+C or kill to stop", flush=True)
        loop.run()
        return
    pipe = Gst.parse_launch(
        # PipeWire 1.6 refuses untyped streams ("target not found").
        f"pipewiresrc target-object={serial} stream-properties="
        '"props,media.type=Video,media.category=Capture,media.role=Screen"'
        " ! video/x-raw ! videoconvert ! "
        f"videoscale ! video/x-raw,format=GRAY8,width={W},height={H} ! "
        "appsink name=sink emit-signals=true max-buffers=1 drop=true sync=false")

    def on_sample(sink):
        buf = sink.emit("pull-sample").get_buffer()
        ok, info = buf.map(Gst.MapFlags.READ)
        if ok:
            frame = np.frombuffer(info.data, np.uint8)[:W * H].reshape(H, W)
            tracker.feed(frame)
            buf.unmap(info)
        return Gst.FlowReturn.OK

    pipe.get_by_name("sink").connect("new-sample", on_sample)

    def on_msg(_bus, msg):
        if msg.type in (Gst.MessageType.ERROR, Gst.MessageType.WARNING):
            err, dbg = msg.parse_error() if msg.type == Gst.MessageType.ERROR \
                else msg.parse_warning()
            print(f"capture {msg.type.first_value_nick}: {err.message}\n  {dbg}",
                  flush=True)
            if msg.type == Gst.MessageType.ERROR:
                loop.quit()  # stop at once, no half run
        return True

    bus = pipe.get_bus()
    bus.add_signal_watch()
    bus.connect("message", on_msg)
    pipe.set_state(Gst.State.PLAYING)

    if test:
        GLib.timeout_add(5000, loop.quit)
        loop.run()
        pipe.set_state(Gst.State.NULL)
        n = len(tracker.log)
        pan = sum(dx for _, dx in tracker.log)
        print(f"capture test: {n} frames in 5 s ({n / 5:.0f} fps), "
              f"total pan {pan:.0f} px (move the camera to see it change)")
        return

    stick = {"rx": 0.0}
    GLib.timeout_add(4, lambda: ds.send(0, 0, stick["rx"], 0, 0, 0, set(),
                                        (0, 0)) or True)

    plan, t = [], 20.0
    for d in LEVELS:
        for sign in (1, -1):
            plan.append((t, sign * d))
            t += HOLD
        plan.append((t, 0.0))
        t += 0.4
    end = t
    start = time.monotonic()
    marks = []
    print("Virtual DualSense is up. If chiaki-ng was already streaming,\n"
          "reconnect it now so it picks this pad up, then click into it.\n"
          f"Measuring starts in 20 s, takes {end - 20:.0f} s. "
          "Don't touch the mouse.", flush=True)

    def step():
        now = time.monotonic() - start
        while plan and plan[0][0] <= now:
            _, v = plan.pop(0)
            stick["rx"] = v
            marks.append((start + now, v))
        if now >= end:
            loop.quit()
            return False
        return True

    GLib.timeout_add(5, step)
    loop.run()
    stick["rx"] = 0.0
    pipe.set_state(Gst.State.NULL)
    ds.close()
    if len(tracker.log) < 100 or not any(v == 1.0 for _, v in marks):
        sys.exit("no usable capture, nothing saved (see errors above)")

    rows = []
    for (t0, v), (t1, _) in zip(marks, marks[1:]):
        if v:
            rows.append((abs(v), -tracker.rate(t0 + SETTLE, t1) * (1 if v > 0 else -1)))
    # Ramp: rate in 50 ms bins after the first full-right hold starts.
    full = [t0 for t0, v in marks if v == 1.0][0]
    peak = max(abs(r) for d, r in rows if d == 1.0)
    ramp = None
    for k in range(20):
        r = -tracker.rate(full + k * 0.05, full + (k + 1) * 0.05)
        if peak and r >= 0.9 * peak:
            ramp = k * 50
            break

    span = (tracker.log[-1][0] - tracker.log[0][0]) if len(tracker.log) > 1 else 0
    print(f"frames analysed: {len(tracker.log)} over {span:.1f} s "
          f"({len(tracker.log) / span if span else 0:.0f} fps)")
    print("raw pan px/s:", " ".join(f"{d:g}:{r:.0f}" for d, r in rows))
    levels = sorted({d for d, _ in rows})
    # Average both directions; abs() so a flipped sign still counts.
    rates = [float(np.mean([abs(r) for d2, r in rows if d2 == d])) for d in levels]
    top = max(rates) or 1.0
    norm = [max(0.0, r / top) for r in rates]
    print("\nstick   turn (fraction of max)")
    for d, n in zip(levels, norm):
        print(f" {d:4.2f}   {n:5.3f}  {'#' * int(n * 40)}")
    print(f"ramp to 90% at full stick: {ramp} ms" if ramp is not None
          else "ramp: not detected")
    if top < 50:
        sys.exit("The picture barely moved: was chiaki-ng visible and in game?")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as fh:
        json.dump({"stick": levels, "turn": norm, "ramp_ms": ramp,
                   "px_per_s_full": top}, fh, indent=1)
    print(f"saved {OUT}; restart mouse-pad.py to use it")


if __name__ == "__main__":
    main()

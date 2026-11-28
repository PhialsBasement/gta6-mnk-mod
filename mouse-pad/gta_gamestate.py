"""GTA VI game state, read on the PS5 by the ps5repl payload.

ps5repl's `state` command answers "ok <in_vehicle 0|1> <in_menu 0|1>" or "err <reason>";
see ps5repl/cmd_gta.c in this project for where those flags live in the game.
"""
import os
import socket
import struct
import threading
import time

import gta_closefix
import gta_fps
import gta_patches
import gta_tuning
import gta_weather

# The PS5 running ps5repl; set PS5_HOST to override.
PS5 = os.environ.get("PS5_HOST", "192.168.137.217")
REPL_PORT = 9890
PROMPT = b"> "

POLL_S = 0.05
RETRY_S = 2.0
PATCH_CHECK_S = 5.0   # how often to confirm the look patches survive (2 small reads)
# Patch only once the game has been in the world this long without interruption: during
# bring-up its action table can still move, and a write would land in freed memory.
PATCH_SETTLE_S = 10.0
FRAME_TIME = 0xE76885C        # float: the game's current frame time (s)
FRAME_S_MIN, FRAME_S_MAX = 1 / 240, 1 / 10   # outside this a read is not a frame time
STOCK_FRAME_S = 1 / 30
TIMEOUT_S = 1.0
WRITE_MAX = 256       # bytes per ps5repl write command (WRITE_MAX in cmd_write.c)
AWRITE_MAX = 16       # bytes per ps5repl awrite command (AWRITE_MAX in cmd_write.c)


class Repl:
    """One connection to ps5repl; every reply ends with the prompt."""

    def __init__(self):
        self.sock = socket.create_connection((PS5, REPL_PORT), timeout=TIMEOUT_S)
        self._read_reply()  # banner

    def close(self):
        self.sock.close()

    def _read_reply(self):
        buf = b""
        while not buf.endswith(PROMPT):
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("ps5repl closed the connection")
            buf += chunk
        return buf[: -len(PROMPT)].decode(errors="replace").strip()

    def command(self, line):
        self.sock.sendall(line.encode() + b"\n")
        return self._read_reply()

    def read(self, addr, n):
        """n bytes at addr; raises RuntimeError with ps5repl's message on failure."""
        text = self.command("read %x %x" % (addr, n))
        raw = b""
        for line in text.splitlines()[1:]:
            raw += bytes.fromhex("".join(line.split(":", 1)[1].split("  ")[0].split()))
        if len(raw) != n:
            raise RuntimeError(text)
        return raw

    def write(self, addr, data, live_code=False):
        """live_code: rewrite code the game may be running, with atomic 8-byte stores
        (ps5repl awrite, up to AWRITE_MAX bytes) and without pausing the game."""
        if live_code and len(data) > AWRITE_MAX:
            raise ValueError("a live-code write is limited to %d bytes" % AWRITE_MAX)
        step = AWRITE_MAX if live_code else WRITE_MAX
        for at in range(0, len(data), step):
            piece = data[at:at + step]
            text = self.command("%s %x %s" % ("awrite" if live_code else "write", addr + at, piece.hex()))
            if "(verified)" not in text:
                raise RuntimeError(text)


def parse_state(reply):
    """(in_vehicle, in_menu) from a `state` reply; raises ValueError with the reason."""
    parts = reply.split()
    if len(parts) != 3 or parts[0] != "ok":
        raise ValueError(reply or "empty reply")
    return parts[1] == "1", parts[2] == "1"


class GameState:
    """Polls the game on a thread; `vehicle` and `menu` are None while unknown.

    With a look_scale, also keeps gta_patches, gta_tuning and gta_weather applied (a game
    restart undoes them); `patches` describes their state.
    """

    def __init__(self, look_scale=None, fps=0):
        self.vehicle = None
        self.frame_s = STOCK_FRAME_S      # the game's frame time, read with each poll
        self.fps = fps                    # frame-rate unlock target; 0 leaves it stock
        self.menu = None
        self.error = "starting"
        self.look_scale = look_scale
        self.tuning = gta_tuning.Tuning()
        self.patches = "off" if not look_scale else "waiting for the game"
        self._stop = False
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def close(self):
        self._stop = True

    def _keep_patched(self, repl):
        try:
            if not gta_patches.is_applied(repl, self.look_scale):
                gta_patches.apply(repl, self.look_scale)
            tuning = self.tuning.keep_applied(repl)
            weather = gta_weather.keep_applied(repl)
            fps = gta_fps.keep_applied(repl, self.fps) if self.fps else "fps stock"
            close = gta_closefix.keep_applied(repl)
            self.patches = "applied (look scale %g; %s; %s; %s; %s)" % (
                self.look_scale, tuning, weather, fps, close)
        except (RuntimeError, OSError, ValueError) as e:
            self.patches = "not applied: %s" % e

    def _poll(self, repl):
        # Title and loading screens also answer ok, with in_menu set (no gameplay
        # controls), so the wait counts gameplay time only. A failed `state` raises and
        # ends this call, which restarts the wait after a crash or game restart.
        in_world_since = None
        next_patch_check = 0.0
        if self.look_scale:
            self.patches = "waiting for %gs of gameplay" % PATCH_SETTLE_S
        while not self._stop:
            self.vehicle, self.menu = parse_state(repl.command("state"))
            self.error = None
            frame_s = struct.unpack("<f", repl.read(gta_patches.BASE + FRAME_TIME, 4))[0]
            if FRAME_S_MIN <= frame_s <= FRAME_S_MAX:
                self.frame_s = frame_s
            now = time.monotonic()
            time.sleep(POLL_S)
            if not self.look_scale or self.menu:
                continue
            if in_world_since is None:
                in_world_since = now
            if now - in_world_since < PATCH_SETTLE_S or now < next_patch_check:
                continue
            self._keep_patched(repl)
            next_patch_check = now + PATCH_CHECK_S

    def _run(self):
        while not self._stop:
            repl = None
            try:
                repl = Repl()
                self._poll(repl)
            except (OSError, ValueError) as e:
                # ps5repl or the game unavailable: report it and retry later.
                self.vehicle = self.menu = None
                self.error = "%s: %s" % (type(e).__name__, e)
                time.sleep(RETRY_S)
            finally:
                if repl:
                    repl.close()

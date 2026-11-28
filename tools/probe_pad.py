"""Move a temporary virtual mouse and report what the bridge's virtual DualSense sends.

Reads input reports (id 0x01) from the bridge's hidraw node and counts how
often the right stick X byte (offset 3, 128 = centre) leaves centre.
"""
import os, select, sys, time
import evdev
from evdev import UInput, ecodes as e

HIDRAW = sys.argv[1]
CENTRE_BAND = 2          # rx bytes within 128 +- this count as centred
fd = os.open(HIDRAW, os.O_RDONLY | os.O_NONBLOCK)
ui = UInput({e.EV_KEY: [e.BTN_LEFT, e.BTN_RIGHT], e.EV_REL: [e.REL_X, e.REL_Y]}, name="probe mouse")
time.sleep(3)            # bridge rescans devices every 2 s

def drain(seconds, move):
    end = time.monotonic() + seconds
    reports = moved = 0
    while time.monotonic() < end:
        if move:
            ui.write(e.EV_REL, e.REL_X, 3); ui.syn()
        r, _, _ = select.select([fd], [], [], 0.002)
        while r:
            try:
                rep = os.read(fd, 64)
            except BlockingIOError:
                break
            if rep and rep[0] == 0x01:
                reports += 1
                if abs(rep[3] - 128) > CENTRE_BAND:
                    moved += 1
            r, _, _ = select.select([fd], [], [], 0)
    return reports, moved

print("idle   (reports, rx off-centre):", drain(1.0, False))
print("moving (reports, rx off-centre):", drain(1.0, True))
ui.close(); os.close(fd)

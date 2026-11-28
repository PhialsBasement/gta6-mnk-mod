"""Send ps5repl commands from the command line: repl.py 'cmd1' 'cmd2' ..."""
import os, socket, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "mouse-pad"))
from gta_gamestate import PS5, REPL_PORT  # noqa: E402
s = socket.create_connection((PS5, REPL_PORT), timeout=40)
def reply():
    buf = b""
    while not buf.endswith(b"> "):
        chunk = s.recv(65536)
        if not chunk: return buf.decode(errors="replace") + "<closed>"
        buf += chunk
    return buf[:-2].decode(errors="replace").rstrip()
reply()
for cmd in sys.argv[1:]:
    s.sendall(cmd.encode() + b"\n"); print(">", cmd); print(reply())

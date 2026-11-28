"""gta_gamestate against a fake ps5repl: state is read, errors are reported, reconnects work."""
import socket, sys, threading, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "mouse-pad"))
import gta_gamestate as gs

REPLIES = iter(["ok 1 0", "ok 0 1", "err game not running"])   # what the fake server answers, in order
current = {"reply": next(REPLIES)}

def fake_server(srv):
    while True:
        conn, _ = srv.accept()
        conn.sendall(b"ps5repl\n> ")
        f = conn.makefile("rb")
        for line in f:
            if line.strip() == b"state":
                conn.sendall(current["reply"].encode() + b"\n> ")
        conn.close()

srv = socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("127.0.0.1", 0)); srv.listen(1)
threading.Thread(target=fake_server, args=(srv,), daemon=True).start()
gs.PS5, gs.REPL_PORT, gs.RETRY_S = "127.0.0.1", srv.getsockname()[1], 0.2

g = gs.GameState()
def settle(): time.sleep(0.3); return (g.vehicle, g.menu, g.error)

print("server says 'ok 1 0' -> expect (True, False, None):", settle())
current["reply"] = next(REPLIES)
print("server says 'ok 0 1' -> expect (False, True, None):", settle())
current["reply"] = next(REPLIES)
print("server says 'err ...' -> expect (None, None, 'ValueError: err game not running'):", settle())
current["reply"] = "ok 1 0"
print("server recovers -> expect (True, False, None):", settle())
g.close()

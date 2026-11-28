"""Read GTA VI memory through CheatRunner's address-debug endpoint.

Adds a read-only "probe" mod to the in-use cheat file (its 'expected' bytes are one byte
longer than 'on', which makes CheatRunner treat the mod as invalid, so it can never be
enabled or written), then asks address-debug for the current bytes at each address.

Usage: cr_probe.py rel:OFFSET:LEN [abs:ADDRESS:LEN ...]   (hex numbers)
"""
import ftplib
import os
import io
import json
import sys
import urllib.request

PS5 = os.environ.get("PS5_HOST", "192.168.137.217")
FTP_PORT = 2121
CR_PORT = 9999
TITLE = "PPSA38500"
CHEAT_FILE = "/data/cheatrunner/cheats/json/PPSA38500_01.002.001.json"
PROBE_NAME = "zz probe (read-only, cannot be enabled)"
HTTP_TIMEOUT_S = 5


def ftp():
    f = ftplib.FTP()
    f.connect(PS5, FTP_PORT, timeout=15)
    f.login()
    return f


def probe_entry(kind, addr, length):
    zeros = "00" * length
    entry = {"offset": f"{addr:X}", "on": zeros, "off": zeros, "expected": zeros + "00"}
    if kind == "abs":
        entry["absolute"] = True
    return entry


def install_probe(entries):
    f = ftp()
    buf = io.BytesIO()
    f.retrbinary(f"RETR {CHEAT_FILE}", buf.write)
    doc = json.loads(buf.getvalue())
    doc["mods"] = [m for m in doc["mods"] if m.get("name") != PROBE_NAME]
    doc["mods"].append({"name": PROBE_NAME, "type": "checkbox", "memory": entries})
    f.storbinary(f"STOR {CHEAT_FILE}", io.BytesIO(json.dumps(doc, indent=2).encode()))
    f.quit()


def read_probe():
    url = f"http://{PS5}:{CR_PORT}/api/cheats/address-debug?titleId={TITLE}"
    with urllib.request.urlopen(url, timeout=HTTP_TIMEOUT_S) as r:
        doc = json.load(r)
    probe = next(m for m in doc["mods"] if m["name"] == PROBE_NAME)
    out = []
    for p in probe["patches"]:
        want = "absolute" if p.get("absoluteFlag") else "relative"
        cand = next(c for c in p["candidates"] if c["mode"] == want)
        out.append((p["offset"], want, cand.get("address"), cand.get("current") if cand.get("readOk") else None))
    return doc["game"], out


def main():
    specs = []
    for arg in sys.argv[1:]:
        kind, addr, length = arg.split(":")
        specs.append((kind, int(addr, 16), int(length, 16)))
    install_probe([probe_entry(k, a, n) for k, a, n in specs])
    game, values = read_probe()
    print("game:", game)
    for off, mode, addr, cur in values:
        print(f"{mode:8s} {off:>14s} @ {addr}: {cur}")


if __name__ == "__main__":
    main()

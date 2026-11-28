import ftplib, sys
host, port, root = sys.argv[1], int(sys.argv[2]), sys.argv[3]
ftp = ftplib.FTP(); ftp.connect(host, port, timeout=30); ftp.login()
def du(path):
    total = 0; lines = []
    ftp.retrlines(f"LIST {path}", lines.append)
    for line in lines:
        parts = line.split(None, 8)
        if len(parts) < 9 or parts[8] in (".", ".."):
            continue
        child = f"{path}/{parts[8]}"
        total += du(child) if line.startswith("d") else int(parts[4])
    return total
print(du(root) / 2**30, "GiB")

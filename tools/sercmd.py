#!/usr/bin/env python3
"""Type one command on the router console through serial_term.py's FIFO
and print what the console answered (from the serial log).

    python3 tools/sercmd.py 'ifconfig wan0' [--wait 3]
"""
import argparse, os, time

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument("cmd")
ap.add_argument("--wait", type=float, default=3.0)
ap.add_argument("--fifo", default=os.path.join(HERE, "..", "logs", "serial.in"))
ap.add_argument("--log", default=os.path.join(HERE, "..", "logs", "cfe-abort-test.txt"))
a = ap.parse_args()

start = os.path.getsize(a.log)
fd = os.open(a.fifo, os.O_WRONLY | os.O_NONBLOCK)
os.write(fd, (a.cmd + "\n").encode())
os.close(fd)
time.sleep(a.wait + len(a.cmd) * 0.002)
with open(a.log, "rb") as f:
    f.seek(start)
    out = f.read().replace(b"\0", b"").replace(b"\r", b"")
print(out.decode("utf-8", "replace"))

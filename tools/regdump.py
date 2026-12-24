#!/usr/bin/env python3
"""Read the Ethernet switch registers of a running NetBSD, byte by byte,
over the serial console, to compare two states.

usage: regdump.py OUTFILE            read (needs serial_term.py running and
                                     a root prompt on the console)
       regdump.py --diff FILE FILE   show what differs

Uses hw.bcmeth0.page, which allows only pages that are known to answer.
"""
import os, re, sys, time

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.environ.get("SERIAL_LOG", LAB + "/logs/cfe-abort-test.txt")
FIFO = LAB + "/logs/serial.in"
PAGES = [0, 1, 2, 3, 4, 5, 0x0a, 0x30, 0x31, 0x32, 0x34, 0x40]

def load(path):
    return {l[:5]: l[6:].split() for l in open(path) if l.strip()}

if sys.argv[1:2] == ["--diff"] and len(sys.argv) == 4:
    a, b = load(sys.argv[2]), load(sys.argv[3])
    for k in sorted(set(a) & set(b)):
        for i, (x, y) in enumerate(zip(a[k], b[k])):
            if x != y:
                print("page %s reg %02x  %s  %s" % (k[:2], int(k[3:], 16) + i, x, y))
    for k in sorted(set(a) ^ set(b)):
        print("row %s is in one file only" % k)
    sys.exit(0)
if len(sys.argv) != 2 or sys.argv[1].startswith("-"):
    sys.exit(__doc__)

out = {}
for i in range(3):              # kernel messages can spoil a line: read again
    pos = os.path.getsize(LOG)
    todo = [p for p in PAGES if any("%02x %02x" % (p, r) not in out
                                    for r in range(0, 256, 16))]
    if not todo:
        break
    fd = os.open(FIFO, os.O_WRONLY | os.O_NONBLOCK)
    os.write(fd, ("for p in %s; do sysctl -q -w hw.bcmeth0.page=$p; done; echo PA''GES%d\n"
                  % (" ".join(map(str, todo)), i)).encode())
    os.close(fd)
    end, text = time.time() + 25, ""
    while time.time() < end and "PAGES%d" % i not in text:
        time.sleep(0.2)
        with open(LOG, "rb") as f:
            f.seek(pos)
            text = f.read().decode("latin1")
    for k, v in re.findall(r"P ([0-9a-f]{2} [0-9a-f]{2})((?: [0-9a-f]{2}){16}) Z", text):
        out[k] = v.strip()
print("%d of %d rows" % (len(out), len(PAGES) * 16))
with open(sys.argv[1], "w") as f:
    f.writelines("%s %s\n" % kv for kv in sorted(out.items()))

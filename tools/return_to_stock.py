#!/usr/bin/env python3
"""Go back to the stock firmware from a NetBSD started from flash.

The first stage (loader/stage1, flash build) waits a few seconds for the
word "stock" on the serial console.  It then erases block 425, the
version head of slot 1, and resets; CFE starts the stock firmware from
slot 0.  This script waits for that prompt and sends the word.

Needs tools/serial_term.py running (it writes the log and reads
logs/serial.in).  Start this first, then reboot the router or switch it
off and on.

usage: return_to_stock.py [seconds to wait, default 540]
"""
import os, sys, time

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.environ.get("SERIAL_LOG", LAB + "/logs/cfe-abort-test.txt")
FIFO = LAB + "/logs/serial.in"
WAIT = int(sys.argv[1]) if len(sys.argv) > 1 else 540

pos, buf, sent, start = os.path.getsize(LOG), b"", False, time.time()
print("waiting for the first stage ...", flush=True)
while time.time() - start < WAIT:
    with open(LOG, "rb") as f:
        f.seek(pos)
        new = f.read()
    pos += len(new)
    buf += new
    if not sent and b'type "stock"' in buf:
        fd = os.open(FIFO, os.O_WRONLY | os.O_NONBLOCK)
        os.write(fd, b"stock")
        os.close(fd)
        sent = True
        print("sent the word", flush=True)
    if b"mach_init" in buf:
        sys.exit("NetBSD started: the word came too late or was not taken")
    if sent and b"Linux version" in buf:
        print("the stock firmware is starting")
        sys.exit(0)
    time.sleep(0.05)
sys.exit("no first stage prompt" if not sent else "sent, but no stock boot seen")

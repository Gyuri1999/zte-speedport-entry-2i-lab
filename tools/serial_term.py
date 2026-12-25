#!/usr/bin/env python3
"""Interactive serial terminal with logging, for the bench console.

Unlike serial_capture.py this one WRITES to the port: whatever you type is
sent to the router. Use it for the CFE boot-interrupt test and later for
the NetBSD console.

    python3 tools/serial_term.py /dev/cu.PL2303G-USBtoUART11230 logs/cfe-test.txt
    python3 tools/serial_term.py PORT LOG --spam " " --spam-secs 15

Lines written to the FIFO --inject (default logs/serial.in) are sent to the
router too, one character at a time with a pause after each line, so
another program (tools/sercmd.py) can type commands on the console:
the UART has no flow control and drops input that arrives too fast.

--spam sends the given key every 50 ms for --spam-secs seconds after the
port opens (power the router on right after starting). Keystrokes typed by
you are sent as-is; Ctrl-] quits. 115200 8-N-1, no flow control. DTR/RTS
are held low so the adapter does not toggle them on open.
"""
import argparse
import os
import select
import sys
import termios
import time
import tty

import serial


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("port")
    ap.add_argument("log")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--spam", default=None, help="key to send repeatedly at start")
    ap.add_argument("--spam-secs", type=float, default=15.0)
    ap.add_argument("--inject", default=os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "logs", "serial.in"),
        help="FIFO whose lines are typed on the console")
    ap.add_argument("--cr-delay", type=float, default=0.3,
                    help="seconds to wait after each injected line")
    a = ap.parse_args()

    s = serial.Serial()
    s.port, s.baudrate, s.timeout = a.port, a.baud, 0
    s.dtr = s.rts = False
    s.open()

    log = open(a.log, "ab", buffering=0)
    log.write(("\n=== serial_term %s %s ===\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), a.port)).encode())

    if not os.path.exists(a.inject):
        os.mkfifo(a.inject, 0o600)
    inj = os.open(a.inject, os.O_RDONLY | os.O_NONBLOCK)
    inj_keep = os.open(a.inject, os.O_WRONLY)   # no EOF when writers leave
    pending = b""

    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    tty.setraw(fd)
    spam_until = time.time() + a.spam_secs if a.spam else 0
    next_spam = 0.0
    sys.stdout.write("[serial_term] connected, Ctrl-] to quit%s\r\n"
                     % (", sending %r for %.0fs" % (a.spam, a.spam_secs) if a.spam else ""))
    sys.stdout.flush()
    try:
        while True:
            now = time.time()
            if a.spam and now < spam_until and now >= next_spam:
                s.write(a.spam.encode())
                next_spam = now + 0.05
            r, _, _ = select.select([fd, s.fileno(), inj], [], [], 0.02)
            if inj in r:
                pending += os.read(inj, 4096)
            if pending:
                # one character every 2 ms; after a line, wait for the shell
                ch, pending = pending[:1], pending[1:]
                if ch == b"\n":
                    ch = b"\r"
                s.write(ch)
                time.sleep(a.cr_delay if ch == b"\r" else 0.002)
            if s.fileno() in r:
                data = s.read(4096)
                if data:
                    log.write(data)
                    os.write(sys.stdout.fileno(), data.replace(b"\n", b"\r\n"))
            if fd in r:
                ch = os.read(fd, 64)
                if b"\x1d" in ch:
                    break
                s.write(ch)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
        s.close()
        os.close(inj)
        os.close(inj_keep)
        log.close()
        print("\n[serial_term] closed, log: %s" % a.log)


if __name__ == "__main__":
    main()

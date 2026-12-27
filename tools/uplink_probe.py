#!/usr/bin/env python3
"""Steady small traffic through the router, with the time of every request, to
compare receiver settings that are changed meanwhile (tool rxset or rxgain).

usage: uplink_probe.py seconds out.json [interface]

Sends 20 echo requests and 10 DNS questions a second to 1.1.1.1, bound to the
cable.  out.json: [[kind, time sent, seconds to the answer or null], ...]
"""
import json, os, socket, struct, sys, threading, time

SECS, OUT = int(sys.argv[1]), sys.argv[2]
IF = sys.argv[3] if len(sys.argv) > 3 else "en8"
res = []

def dns():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.IPPROTO_IP, 25, socket.if_nametoindex(IF))  # IP_BOUND_IF
    s.setblocking(False)
    sent, got, t0, n = {}, {}, time.time(), 0
    while time.time() < t0 + SECS + 1:
        now = time.time()
        if n < SECS * 10 and now >= t0 + n / 10:
            try:
                s.sendto(struct.pack(">HHHHHH", n, 0x100, 1, 0, 0, 0) +
                         b"\x07example\x03com\x00\x00\x01\x00\x01", ("1.1.1.1", 53))
            except OSError:
                pass
            sent[n] = now
            n += 1
        try:
            i = struct.unpack(">H", s.recv(2000)[:2])[0]
            got.setdefault(i, time.time())
        except BlockingIOError:
            time.sleep(.002)
    res.extend(["dns", t, got[i] - t if i in got else None] for i, t in sent.items())

def cksum(b):
    n = sum(struct.unpack(">%dH" % (len(b) // 2), b))
    while n >> 16:
        n = (n & 0xffff) + (n >> 16)
    return ~n & 0xffff

def icmp():
    # ping(8) of macOS sends at most ten a second without root
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_ICMP)
    s.setsockopt(socket.IPPROTO_IP, 25, socket.if_nametoindex(IF))
    s.setblocking(False)
    me = os.getpid() & 0xffff
    sent, got, t0, n = {}, {}, time.time(), 0
    while time.time() < t0 + SECS + 1:
        now = time.time()
        if n < SECS * 20 and now >= t0 + n / 20:
            q = struct.pack(">BBHHH", 8, 0, 0, me, n) + b"spdprobe" * 5
            q = q[:2] + struct.pack(">H", cksum(q)) + q[4:]
            try:
                s.sendto(q, ("1.1.1.1", 0))
            except OSError:
                pass
            sent[n] = now
            n += 1
        try:
            b = s.recv(2000)
            b = b[(b[0] & 15) * 4:] if b[0] >> 4 == 4 else b
            if b[0] == 0 and struct.unpack(">H", b[4:6])[0] == me:
                got.setdefault(struct.unpack(">H", b[6:8])[0], time.time())
        except BlockingIOError:
            time.sleep(.002)
    res.extend(["icmp", t, got[i] - t if i in got else None] for i, t in sent.items())

th = [threading.Thread(target=f) for f in (dns, icmp)]
[t.start() for t in th]
[t.join() for t in th]
json.dump(res, open(OUT, "w"))
for k in ("icmp", "dns"):
    r = [x for x in res if x[0] == k]
    print(k, sum(x[2] is not None for x in r), "of", len(r))

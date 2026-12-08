#!/usr/bin/env python3
"""Test a DHCP server through one interface without changing its settings.

Sends DISCOVER and then REQUEST with a made-up client MAC and hostname,
and prints the server's OFFER and ACK.  Needs root (port 68).

usage: sudo python3 tools/dhcp_probe.py [ifname] [hostname]
       (default en8, probe)
"""
import os, random, socket, struct, sys, time

IFNAME = sys.argv[1] if len(sys.argv) > 1 else "en8"
HOST = (sys.argv[2] if len(sys.argv) > 2 else "probe").encode()
IP_BOUND_IF = 25            # macOS: send through this interface only
MAC = bytes([0x02, 0x00, 0x5e, 0x10, 0x20, random.randrange(256)])
XID = random.getrandbits(32)
NAMES = {1: "netmask", 3: "router", 6: "dns", 15: "domain", 28: "broadcast",
         51: "lease", 53: "type", 54: "server", 58: "renew", 59: "rebind"}
TYPES = {1: "DISCOVER", 2: "OFFER", 3: "REQUEST", 5: "ACK", 6: "NAK"}


def packet(msgtype, extra=b""):
    p = struct.pack("!BBBBIHH4s4s4s4s16s64s128sI", 1, 1, 6, 0, XID, 0,
                    0x8000, b"\0" * 4, b"\0" * 4, b"\0" * 4, b"\0" * 4,
                    MAC + b"\0" * 10, b"", b"", 0x63825363)
    p += bytes([53, 1, msgtype, 12, len(HOST)]) + HOST + extra + b"\xff"
    return p + b"\0" * max(0, 300 - len(p))


def options(data):
    opts, i = {}, 240
    while i < len(data) and data[i] != 255:
        if data[i] == 0:
            i += 1
            continue
        opts[data[i]] = data[i + 2:i + 2 + data[i + 1]]
        i += 2 + data[i + 1]
    return opts


def show(data):
    opts = options(data)
    print("  %s yiaddr %s" % (TYPES.get(opts[53][0], opts[53][0]),
                              socket.inet_ntoa(data[16:20])))
    for k, v in sorted(opts.items()):
        if k == 53:
            continue
        if k in (51, 58, 59):
            v = "%ds" % struct.unpack("!I", v)[0]
        elif k == 15:
            v = v.decode()
        elif len(v) % 4 == 0:
            v = " ".join(socket.inet_ntoa(v[j:j + 4])
                         for j in range(0, len(v), 4))
        print("    %-9s %s" % (NAMES.get(k, k), v))
    return opts


def wait(s, want):
    end = time.time() + 5
    while time.time() < end:
        s.settimeout(end - time.time())
        try:
            data = s.recv(1500)
        except socket.timeout:
            break
        if len(data) > 240 and data[0] == 2 and \
           struct.unpack("!I", data[4:8])[0] == XID:
            return data
    sys.exit("no %s within 5 s" % want)


s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
s.setsockopt(socket.IPPROTO_IP, IP_BOUND_IF, socket.if_nametoindex(IFNAME))
s.bind(("", 68))
print("client %s, hostname %s, via %s" %
      (":".join("%02x" % b for b in MAC), HOST.decode(), IFNAME))

s.sendto(packet(1), ("255.255.255.255", 67))
print("DISCOVER sent")
offer = wait(s, "OFFER")
o = show(offer)
s.sendto(packet(3, bytes([50, 4]) + offer[16:20] + bytes([54, 4]) + o[54]),
         ("255.255.255.255", 67))
print("REQUEST sent")
show(wait(s, "ACK"))

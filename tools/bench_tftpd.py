#!/usr/bin/env python3
"""Tiny TFTP server for the lab bench (no sudo: high port).
  - WRQ (router uploads to Mac): saved into <dir>/in/
  - RRQ (router downloads from Mac): served from <dir>/out/
Only bare filenames are accepted. Binds to the given local IP only.
usage: tftpd.py <bind-ip> <port> <dir>
"""
import os, re, socket, struct, sys

bind_ip, port, base = sys.argv[1], int(sys.argv[2]), sys.argv[3]
IN, OUT = os.path.join(base, "in"), os.path.join(base, "out")
os.makedirs(IN, exist_ok=True); os.makedirs(OUT, exist_ok=True)
SAFE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")

def err(sock, addr, msg):
    sock.sendto(struct.pack("!HH", 5, 0) + msg.encode() + b"\0", addr)

def recv_file(addr, name):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind((bind_ip, 0)); s.settimeout(5)
    path = os.path.join(IN, name); total = 0; expect = 1
    s.sendto(struct.pack("!HH", 4, 0), addr)
    with open(path, "wb") as f:
        tries = 0
        while True:
            try:
                pkt, a = s.recvfrom(65536)
            except socket.timeout:
                tries += 1
                if tries > 5: print(f"  timeout receiving {name}", flush=True); return
                s.sendto(struct.pack("!HH", 4, expect - 1 & 0xffff), addr); continue
            if a != addr or len(pkt) < 4: continue
            op, blk = struct.unpack("!HH", pkt[:4])
            if op != 3: continue
            if blk == expect & 0xffff:
                data = pkt[4:]; f.write(data); total += len(data); expect += 1
                s.sendto(struct.pack("!HH", 4, blk), addr)
                if len(data) < 512: break
            else:
                s.sendto(struct.pack("!HH", 4, blk), addr)
    print(f"RECEIVED {name}: {total} bytes -> {path}", flush=True)

def send_file(addr, name):
    path = os.path.join(OUT, name)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind((bind_ip, 0)); s.settimeout(3)
    if not os.path.isfile(path): err(s, addr, "not found"); print(f"  RRQ {name}: not found", flush=True); return
    data = open(path, "rb").read(); blk = 1; off = 0
    while True:
        chunk = data[off:off + 512]
        pkt = struct.pack("!HH", 3, blk & 0xffff) + chunk
        for _ in range(6):
            s.sendto(pkt, addr)
            try:
                r, a = s.recvfrom(1024)
                if a == addr and len(r) >= 4 and struct.unpack("!HH", r[:4]) == (4, blk & 0xffff): break
            except socket.timeout:
                continue
        else:
            print(f"  timeout sending {name}", flush=True); return
        off += 512; blk += 1
        if len(chunk) < 512: break
    print(f"SENT {name}: {len(data)} bytes", flush=True)
    # boot_netbsd.py reads this to know that the whole file was acknowledged
    with open(os.path.join(base, "sent.log"), "a") as f:
        f.write(f"{name} {len(data)}\n")

srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); srv.bind((bind_ip, port))
print(f"TFTPD on {bind_ip}:{port}  in={IN} out={OUT}", flush=True)
while True:
    pkt, addr = srv.recvfrom(2048)
    if len(pkt) < 4: continue
    op = struct.unpack("!H", pkt[:2])[0]
    parts = pkt[2:].split(b"\0")
    name = parts[0].decode("ascii", "replace")
    if not SAFE.match(name): err(srv, addr, "bad name"); print(f"  rejected name {name!r}", flush=True); continue
    if op == 2: recv_file(addr, name)
    elif op == 1: send_file(addr, name)

#!/usr/bin/env python3
"""Run spdnsd here against a DNS server that loses queries: it has to ask
again (after 0.6 and 1.7 s), give one answer and never a wrong one.

usage: python3 tools/test_dnsretry.py /path/to/netbsd/src
"""
import random, socket, struct, subprocess, sys, tempfile, threading, time

src = open(sys.argv[1] + "/distrib/evbmips/bcm63381ramdisk/spdnsd/spdnsd.c").read()
def port():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind(("127.0.0.1", 0))
    return s, s.getsockname()[1]
up, upport = port()
tmp, myport = port(); tmp.close()
assert src.count("htons(53)") == 1 and src.count("udpsock(listen_on, 53)") == 1
src = src.replace("htons(53)", "htons(%d)" % upport).replace("udpsock(listen_on, 53)", "udpsock(listen_on, %d)" % myport)

seen = {}                       # name -> times asked
lose = lambda name, k: False    # k = 1 for the first time
def server():
    while True:
        q, a = up.recvfrom(2048)
        name = q[12:q.index(b"\0", 12)]
        seen[name] = seen.get(name, 0) + 1
        if not lose(name, seen[name]):
            up.sendto(q[:2] + b"\x81\x80" + q[4:], a)
threading.Thread(target=server, daemon=True).start()

def query(name, wait=2.5):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(wait)
    i = random.randrange(65536)
    q = struct.pack(">6H", i, 0x100, 1, 0, 0, 0) + bytes([len(name)]) + name + b"\3com\0\0\1\0\1"
    t = time.time(); s.sendto(q, ("127.0.0.1", myport))
    try:
        a = s.recv(2048)
    except socket.timeout:
        return None
    assert a[:2] == q[:2] and a[12:] == q[12:], "wrong answer"
    t = time.time() - t
    s.settimeout(0.05)
    try:
        s.recv(2048); raise AssertionError("two answers")
    except socket.timeout:
        return t

with tempfile.TemporaryDirectory() as d:
    open(d + "/t.c", "w").write(src)
    subprocess.check_call(["cc", "-w", "-g", "-D__dead=", "-fsanitize=address,undefined",
                           "-include", "sys/types.h", "-o", d + "/t", d + "/t.c"])
    p = subprocess.Popen([d + "/t", "-f", "-a", "127.0.0.1", "-h", "r=127.0.0.2", "-u", "127.0.0.1"],
                         stderr=subprocess.DEVNULL)
    try:
        time.sleep(1.5)
        t = query(b"one"); assert t is not None and t < 0.3, t
        time.sleep(2); assert seen[b"\3one\3com"] == 1, "asked again after an answer"
        lose = lambda n, k: k < 2
        t = query(b"two"); assert t and 0.5 < t < 0.9, t
        lose = lambda n, k: k < 3
        t = query(b"three"); assert t and 1.6 < t < 2, t
        lose = lambda n, k: True
        assert query(b"never") is None
        time.sleep(1); assert seen[b"\5never\3com"] == 3, seen
        # three of ten lost, forty at a time
        lose = lambda n, k: random.random() < 0.3
        r = []
        def one(i): r.append(query(b"n%d" % i))
        th = [threading.Thread(target=one, args=(i,)) for i in range(400)]
        for i, x in enumerate(th):
            x.start(); time.sleep(0.02)
        for x in th: x.join()
        bad = r.count(None)
        assert bad <= 30, bad
        assert p.poll() is None, "it died"
        print("all right: %d of 400 without an answer when 30%% are lost (120 before)" % bad)
    finally:
        p.kill()

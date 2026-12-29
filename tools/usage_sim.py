#!/usr/bin/env python3
"""Use the router like a computer at home does, and write down what fails.

    python3 tools/usage_sim.py                     30 minutes over en8
    python3 tools/usage_sim.py -m 480              eight hours
    python3 tools/usage_sim.py -i en0              over the Wi-Fi of the router
    python3 tools/usage_sim.py -c en0              the same at the same time
                                                   over en0, past the router

At the same time: pages (six connections at once), name lookups at the
router, a video (a piece every 5 s), a call (25 small packets a second for 10
s, every minute), the router's own page, and an echo request every second to
the router and to the Internet.

With -c a second interface that does not go through the router does the same.
What fails there too is not the router's fault.

Every fault goes to logs/usage-<time>.log at once (logs/ is not in Git); the
summary comes at the end or with Ctrl-C.  Nothing is changed on the router
and no password is needed.  About 1 GB an hour for each interface; -l leaves
the video out (about 150 MB).
"""
import argparse, fcntl, http.client, os, random, select, signal, socket, ssl, struct
import subprocess, sys, threading, time

IP_BOUND_IF = 25                # macOS: this interface only
PAGES = ["www.google.com", "github.com", "www.wikipedia.org", "www.apple.com",
         "www.netbsd.org", "www.skroutz.gr", "www.in.gr", "www.bbc.com",
         "one.one.one.one", "www.debian.org"]
# pieces of a big file from two unrelated places
VIDEO = [("mirrors.edge.kernel.org", "/pub/linux/kernel/v6.x/linux-6.1.tar.xz"),
         ("cdn.kernel.org", "/pub/linux/kernel/v6.x/linux-6.6.tar.xz")]
PIECE = 1200000                 # every 5 s: about 2 Mb/s
KINDS = [("gw", "ping στο router"), ("net", "ping στο internet"),
         ("dns", "DNS από το router"), ("page", "σελίδες"),
         ("video", "βίντεο"), ("call", "κλήση"), ("panel", "panel"),
         ("link", "σύνδεση/διεύθυνση")]

ap = argparse.ArgumentParser(formatter_class=argparse.RawDescriptionHelpFormatter,
                             description=__doc__)
ap.add_argument("-i", "--iface", default="en8")
ap.add_argument("-c", "--control", help="interface past the router")
ap.add_argument("-r", "--router", help="address (default: gateway of the interface)")
ap.add_argument("-m", "--minutes", type=float, default=30)
ap.add_argument("-l", "--light", action="store_true", help="no video")
A = ap.parse_args()

stop = threading.Event()
lock = threading.Lock()
log = None


def opt(iface, name):
    r = subprocess.run(["ipconfig", "getoption", iface, name],
                       capture_output=True, text=True)
    return r.stdout.strip()


def addr(iface):
    return subprocess.run(["ipconfig", "getifaddr", iface],
                          capture_output=True, text=True).stdout.strip()


class Side:
    """One interface with its results."""

    def __init__(self, iface, router):
        self.iface, self.router = iface, router
        self.index = socket.if_nametoindex(iface)
        self.n, self.bad, self.ms = {}, {}, {}
        self.open = {}          # kind -> [first fault, last fault, count]
        self.out = []           # (kind, start, end, count)

    def note(self, kind, ok, ms=0, what=""):
        now = time.time()
        with lock:
            self.n[kind] = self.n.get(kind, 0) + 1
            if ok:
                self.ms.setdefault(kind, []).append(ms)
                o = self.open.pop(kind, None)
                if o and o[2] >= 3:
                    self.out.append((kind, o[0], now, o[2]))
                    write(self, kind, "ξαναδουλεύει μετά από %.0f s" % (now - o[0]))
                return
            self.bad[kind] = self.bad.get(kind, 0) + 1
            o = self.open.setdefault(kind, [now, now, 0])
            o[1] = now
            o[2] += 1
            if o[2] <= 3 or o[2] % 60 == 0:
                write(self, kind, what)

    def sock(self, typ, proto=0):
        s = socket.socket(socket.AF_INET, typ, proto)
        s.setsockopt(socket.IPPROTO_IP, IP_BOUND_IF, self.index)
        return s

    def lookup(self, name, timeout=3.0):
        """A record, asked at the router itself."""
        q = struct.pack(">HHHHHH", random.randrange(65536), 0x0100, 1, 0, 0, 0)
        q += b"".join(bytes([len(p)]) + p.encode() for p in name.split("."))
        q += b"\0\0\1\0\1"
        with self.sock(socket.SOCK_DGRAM) as s:
            end = time.time() + timeout
            for wait in (1.0, timeout):         # asks twice, like a computer
                s.sendto(q, (self.router, 53))
                until = min(end, time.time() + wait)
                while time.time() < until:
                    if not select.select([s], [], [], max(0, until - time.time()))[0]:
                        break
                    a = s.recv(2048)
                    if a[:2] == q[:2]:
                        return self.parse(a, len(q))
        raise OSError("χωρίς απάντηση DNS")

    @staticmethod
    def parse(a, o):
        code, n = a[3] & 15, struct.unpack(">H", a[6:8])[0]
        if code:
            raise OSError("DNS: σφάλμα %d" % code)
        for _ in range(n):
            while a[o] and a[o] < 192:
                o += a[o] + 1
            o += 2 if a[o] else 1
            t, _, _, l = struct.unpack(">HHIH", a[o:o + 10])
            o += 10
            if t == 1:
                return socket.inet_ntoa(a[o:o + 4])
            o += l
        raise OSError("DNS: καμία διεύθυνση")

    def get(self, host, path="/", tls=True, head=None, limit=400000, timeout=12):
        """bytes read; the time limit is for the whole thing"""
        end = time.time() + timeout
        stage = "DNS"
        s = None
        try:
            ip = host if host[0].isdigit() else self.lookup(host)
            stage = "σύνδεση"
            s = self.sock(socket.SOCK_STREAM)
            s.settimeout(6)
            s.connect((ip, 443 if tls else 80))
            if tls:
                stage = "TLS"
                s = ssl.create_default_context().wrap_socket(s, server_hostname=host)
            stage = "απάντηση"
            c = http.client.HTTPConnection(host, timeout=6)
            c.sock = s
            h = {"User-Agent": "Mozilla/5.0", "Accept-Encoding": "identity",
                 "Connection": "close"}
            h.update(head or {})
            c.request("GET", path, headers=h)
            r = c.getresponse()
            if r.status >= 500 or (head and r.status != 206):
                raise OSError("HTTP %d" % r.status)
            stage = "δεδομένα"
            n = 0
            while n < limit:
                if time.time() > end:
                    raise OSError("πολύ αργό, %d kB" % (n // 1000))
                b = r.read(min(65536, limit - n))
                if not b:
                    break
                n += len(b)
            return n
        except (OSError, http.client.HTTPException, IndexError, struct.error) as e:
            raise OSError("%s, %s: %s" % (host, stage, e or type(e).__name__)) from None
        finally:
            if s is not None:
                s.close()


def write(side, kind, what):
    line = "%s %-4s %-6s %s" % (time.strftime("%d/%m %H:%M:%S"), side.iface, kind, what)
    print(line, flush=True)
    log.write(line + "\n")
    log.flush()


def cksum(p):
    s = sum(struct.unpack(">%dH" % (len(p) // 2), p))
    s = (s & 0xffff) + (s >> 16)
    return ~(s + (s >> 16)) & 0xffff


class Echo:
    """Echo requests on one socket."""

    def __init__(self, side, to):
        self.s = side.sock(socket.SOCK_DGRAM, socket.IPPROTO_ICMP)
        self.to, self.id, self.seq = to, random.randrange(65536), 0

    def send(self):
        self.seq = (self.seq + 1) & 0xffff
        p = struct.pack(">BBHHH", 8, 0, 0, self.id, self.seq) + b"usage-sim-------"
        p = p[:2] + struct.pack(">H", cksum(p)) + p[4:]
        self.s.sendto(p, (self.to, 0))
        return self.seq

    def recv(self, wait):
        """sequence number of an answer of ours, or None"""
        end = time.time() + wait
        while True:
            left = end - time.time()
            if left <= 0 or not select.select([self.s], [], [], left)[0]:
                return None
            p = self.s.recv(2048)
            if p[0] >> 4 == 4:
                p = p[(p[0] & 15) * 4:]
            if len(p) >= 8 and p[0] == 0 and struct.unpack(">H", p[4:6])[0] == self.id:
                return struct.unpack(">H", p[6:8])[0]


def pinger(side, kind, to):
    e = None
    while not stop.is_set():
        t = time.time()
        try:
            e = e or Echo(side, to)
            q = e.send()
            while True:
                r = e.recv(max(0.01, t + 1 - time.time()))
                if r is None or r == q:
                    break
            side.note(kind, r is not None, (time.time() - t) * 1000, "χάθηκε")
        except OSError as x:
            side.note(kind, False, what=str(x))
            e = None
        stop.wait(max(0, t + 1 - time.time()))


def every(side, kind, period, fn, jitter=0.0):
    stop.wait(random.random() * min(period, 3))
    while not stop.is_set():
        t = time.time()
        try:
            fn(side)
            side.note(kind, True, (time.time() - t) * 1000)
        except Exception as x:
            if not stop.is_set():
                side.note(kind, False, what=str(x) or type(x).__name__)
        stop.wait(max(0.2, t + period * (1 + jitter * random.random()) - time.time()))


def dns(side):
    side.lookup(random.choice(PAGES + ["www.youtube.com", "gmail.com", "cdn.jsdelivr.net"]))


def page(side):
    """A page: the first connection, then five more for its parts."""
    host = random.choice(PAGES)
    side.get(host)
    errs = []

    def part():
        try:
            side.get(random.choice([host, host, random.choice(PAGES)]), limit=150000)
        except OSError as x:
            errs.append(str(x))
    ts = [threading.Thread(target=part, daemon=True) for _ in range(5)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(25)
    if errs:
        raise OSError("σελίδα %s, λείπουν %d από 5 μέρη: %s" % (host, len(errs), errs[0]))


def video(side):
    host, path = VIDEO[int(time.time() / 60) % len(VIDEO)]
    at = random.randrange(0, 90) * 1000000
    n = side.get(host, path, limit=PIECE, timeout=8,
                 head={"Range": "bytes=%d-%d" % (at, at + PIECE - 1)})
    if n < PIECE:
        raise OSError("%s: κόπηκε στα %d kB" % (host, n // 1000))


def call(side):
    """10 s of 25 packets a second; more than 3 % lost or 60 ms is heard."""
    e = Echo(side, "9.9.9.9")
    sent, rtt = {}, []
    t0 = time.time()
    for i in range(250):
        if stop.is_set():
            return
        sent[e.send()] = time.time()
        while True:
            r = e.recv(max(0.001, t0 + (i + 1) * 0.04 - time.time()))
            if r is None:
                break
            if r in sent:
                rtt.append((time.time() - sent.pop(r)) * 1000)
    while (r := e.recv(0.5)) is not None:
        if r in sent:
            rtt.append((time.time() - sent.pop(r)) * 1000)
    lost = len(sent) / 2.5
    jit = sum(abs(a - b) for a, b in zip(rtt, rtt[1:])) / max(1, len(rtt) - 1)
    if lost > 3 or jit > 60:
        raise OSError("χάθηκε %.0f%%, διακύμανση %.0f ms" % (lost, jit))


def panel(side):
    if side.get(side.router, tls=False, limit=500000, timeout=8) < 200:
        raise OSError("κενή σελίδα")


def link(side):
    ip = addr(side.iface)
    if not ip:
        raise OSError("χωρίς διεύθυνση")
    if ip.startswith("169.254."):
        raise OSError("δεν έδωσε διεύθυνση ο DHCP")
    if ip != side.ip:
        old, side.ip = side.ip, ip
        raise OSError("άλλαξε διεύθυνση, %s σε %s" % (old, ip))


def pct(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(len(v) * p))] if v else 0


def summary(sides, began):
    lines = ["", "=== %.0f λεπτά, από %s ===" %
             ((time.time() - began) / 60, time.strftime("%d/%m %H:%M", time.localtime(began)))]
    for s in sides:
        lines.append("%s (%s)%s" % (s.iface, s.router, "" if s is sides[0] else "  σύγκριση, χωρίς το router"))
        for k, name in KINDS:
            if s.n.get(k):
                b = s.bad.get(k, 0)
                m = s.ms.get(k, [])
                lines.append("  %-20s %6d  λάθη %4d (%4.1f%%)" % (name, s.n[k], b, 100 * b / s.n[k]) +
                             ("  συνήθως %5.0f ms, αργά %5.0f ms" % (pct(m, .5), pct(m, .95))
                              if m and k not in ("call", "link") else ""))
        for k, a, b, n in s.out + [(k, o[0], None, o[2]) for k, o in s.open.items() if o[2] >= 3]:
            lines.append("  διακοπή: %-6s %s, %s" % (k, time.strftime("%d/%m %H:%M:%S", time.localtime(a)),
                         "%.0f s" % (b - a) if b else "δεν τελείωσε"))
    if len(sides) == 2:
        a, c = sides
        worse = []
        for k, name in KINDS:
            na, nc = a.n.get(k, 0), c.n.get(k, 0)
            if na < 10 or nc < 10:
                continue
            fa, fc = a.bad.get(k, 0), c.bad.get(k, 0)
            p = (fa + fc) / (na + nc)
            sd = (p * (1 - p) * (1 / na + 1 / nc)) ** .5
            if fa >= 5 and sd and (fa / na - fc / nc) / sd > 3:
                worse.append("%s %.1f%% έναντι %.1f%%" % (name, 100 * fa / na, 100 * fc / nc))
        lines.append("Χειρότερα μέσω του router: " + ("; ".join(worse) if worse else "τίποτα που να ξεχωρίζει"))
    print("\n".join(lines))
    log.write("\n".join(lines) + "\n")
    log.flush()


def main():
    global log
    sides = []
    for i in [A.iface] + ([A.control] if A.control else []):
        r = (A.router if i == A.iface else None) or opt(i, "router")
        if not addr(i) or not r:
            sys.exit("%s: δεν έχει διεύθυνση ή gateway. Σύνδεσέ το πρώτα." % i)
        s = Side(i, r)
        s.ip = addr(i)
        sides.append(s)
    if len(sides) == 2 and sides[0].router == sides[1].router:
        sys.exit("%s και %s είναι στο ίδιο router (%s), άρα δεν υπάρχει σύγκριση.\n"
                 "Βάλε το Wi-Fi του υπολογιστή σε άλλο δίκτυο, και ξανατρέξε το."
                 % (sides[0].iface, sides[1].iface, sides[0].router))
    d = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(d, exist_ok=True)
    # two at once load the line twice, and neither says anything about it
    global only
    only = open(os.path.join(d, ".usage.lock"), "w")
    try:
        fcntl.flock(only, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("Τρέχει ήδη ένα σε άλλη καρτέλα. Σταμάτα εκείνο πρώτα με Ctrl-C.")
    name = os.path.join(d, time.strftime("usage-%Y%m%d-%H%M%S.log"))
    log = open(name, "w")
    print("Μέσω %s, router %s, %g λεπτά. Σταματάει με Ctrl-C.\nΚαταγραφή: %s" %
          (sides[0].iface, sides[0].router, A.minutes, name), flush=True)
    awake = subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
    signal.signal(signal.SIGTERM, lambda *a: stop.set())
    began = time.time()
    for s in sides:
        jobs = [(pinger, (s, "gw", s.router)), (pinger, (s, "net", "1.1.1.1")),
                (every, (s, "dns", 3, dns, 1)), (every, (s, "page", 8, page, 1)),
                (every, (s, "call", 60, call)), (every, (s, "link", 10, link))]
        if not A.light:
            jobs.append((every, (s, "video", 5, video)))
        if s is sides[0]:
            jobs.append((every, (s, "panel", 30, panel)))
        for f, a in jobs:
            threading.Thread(target=f, args=a, daemon=True).start()
    try:
        while not stop.is_set() and time.time() - began < A.minutes * 60:
            stop.wait(1)
    except KeyboardInterrupt:
        pass
    stop.set()
    time.sleep(0.5)
    with lock:
        summary(sides, began)
    awake.terminate()


main()

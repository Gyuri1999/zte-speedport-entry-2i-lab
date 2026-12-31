#!/usr/bin/env python3
"""Serve the router's dashboard page with made-up data, without a router.

usage: dashboard_mock.py path/to/spwebd.html [port]

The page is distrib/evbmips/bcm63381ramdisk/spwebd.html in the NetBSD
branch.  Listens on 127.0.0.1 only.  Any panel password is accepted, and
settings sent to it are answered with "saved" and forgotten.  Every name
and address below is invented; the MAC addresses are locally administered.
"""
import hashlib, http.server, json, math, os, sys, time, urllib.parse

if len(sys.argv) < 2:
    sys.exit(__doc__)
PAGE = sys.argv[1]
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 8899
T0 = time.time()
CSP = ("default-src 'self'; connect-src 'self' https://raw.githubusercontent.com; "
       "script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self' data:")

# last address byte, host name, MAC, kind, down and up in kbyte/s
DEVICES = [
    (100, "laptop",      "02:00:00:00:01:00", "normal", 620, 45),
    (101, "phone",       "02:00:00:00:01:01", "normal", 210, 18),
    (102, "tv",          "02:00:00:00:01:02", "iot",    480, 6),
    (103, "thermostat",  "02:00:00:00:01:03", "iot",    1,   1),
    (104, "printer",     "02:00:00:00:01:04", "iot",    0,   0),
]

def total(rate, t, k):
    """bytes after t seconds at a rate that rises and falls"""
    return int(rate * 1000 * (t + 6 * math.sin(t / 6 + k) + 6))

def status():
    t = time.time() - T0 + 600
    now = int(time.time())
    rx = sum(total(d[4], t, d[0]) for d in DEVICES)
    tx = sum(total(d[5], t, d[0]) for d in DEVICES)
    def ifc(r, s, ip, mac):
        return {"up": True, "link": True, "rx": r, "tx": s, "rxp": r // 900,
                "txp": s // 900, "err": 0, "mac": mac, "ip": ip,
                "mask": "255.255.255.0"}
    ip = lambda d: "192.168.1.%d" % d[0]
    st = {
        "system": {"hostname": "speedport", "release": "11.1_STABLE",
                   "cpu": "Broadcom BCM63381", "uptime": 273600 + int(t),
                   "load": [0.31, 0.24, 0.18],
                   "mem": {"total": 132964352, "free": 71303168, "file": 9437184},
                   "cpu_busy": round(24 + 9 * math.sin(t / 9), 1), "now": now},
        "ifs": {"bcmeth0": ifc(tx, rx, "192.168.1.1", "02:00:00:00:00:01"),
                "wan0": ifc(rx, tx, "192.168.2.143", "02:00:00:00:00:02"),
                "bnw0": ifc(tx // 3, rx // 3, "192.168.1.1", "02:00:00:00:00:03")},
        "ports": "100F - 100F 100F", "wan_port": 3, "lan1_ports": 0,
        "pass_ports": 0, "mirror_ports": 0, "mirror_to": -1,
        "wan": {"state": "up", "ip": "192.168.2.143", "router": "192.168.2.1",
                "lease": "86400", "since": str(now - 90000)},
        "wan2": {}, "dns": ["9.9.9.9", "149.112.112.112"],
        "leases": [{"mac": d[2], "ip": ip(d), "host": d[1], "left": 80000 - d[0]}
                   for d in DEVICES],
        "acct": [{"ip": ip(d), "rx": total(d[4], t, d[0]),
                  "tx": total(d[5], t, d[0]), "idle": 0 if d[4] else 340}
                 for d in DEVICES],
        "arp": [{"mac": d[2], "ip": ip(d)} for d in DEVICES],
        "devtags": ["%s %s %s" % (d[2], d[3], d[1].capitalize()) for d in DEVICES],
        "conf": {"HOSTNAME": "speedport", "LAN_IP": "192.168.1.1", "DHCP_ON": "yes",
                 "DHCP_RANGE": "192.168.1.100-192.168.1.199", "DHCP_LEASE": "86400",
                 "DNS_UP": "9.9.9.9,149.112.112.112", "WAN_PORT": "3",
                 "WIFI_ON": "yes", "WIFI_MODE": "ap", "WIFI_SSID": "Example",
                 "WIFI_CHAN": "6", "ISOLATE": "no", "VPN_ON": "no", "MQTT_ON": "yes",
                 "MQTT_HOST": "homeassistant.lan", "MQTT_PORT": "1883",
                 "MQTT_USER": "speedport"},
        "wifi_psk": True, "wifi_up": True, "wifi_client": False,
        "wifi_upssid": "Workshop", "uplink": "wan0",
        "wifi_nets": ["Workshop", "Phone hotspot", "Home"],
        "mqtt_pass": True, "mqtt_up": True, "mqtt_state": "connected",
        "block": "ads.example.com\n",
        "adlist": {"name": "HaGeZi light", "count": "60001", "time": str(now - 86400)},
        "dnsstats": {"queries": "18240", "blocked": "3112", "list": "60001", "own": "1"},
        "blocked_ips": [], "forwards": ["tcp 8080 192.168.1.100 80"],
        "statics": ["%s %s" % (DEVICES[4][2], ip(DEVICES[4]))],
        "limits": ["192.168.1.102 20000 5000"],
        "vpn_up": False, "vpn_key": False, "vpn_handshake": "", "flash": "saved",
    }
    st["conf"]["SETUP"] = "new" if MOCK["setup"] == "1" else "done"
    if MOCK["cut"] == "wan":
        st["wan"]["state"] = "down"
    if MOCK["repeater"] == "1":
        st["ifs"]["bnw1"] = st["ifs"]["bnw0"]
        st["ifs"]["bnw0"] = st["ifs"].pop("wan0")
        st["conf"]["WIFI_MODE"] = "repeater"
        st.update(wifi_client=True, wifi_now="Workshop", uplink="bnw0", wan_port=-1)
    return st

def watch():
    now = int(time.time())
    b = []
    for k in range(230, -1, -1):
        lost = 100 if 118 <= k <= 121 else 22 if k in (60, 61, 15) else 0
        ms = 110 + 40 * math.sin(k / 17) + (k * 7919) % 45
        b.append([now // 300 * 300 - k * 300, -1 if lost == 100 else int(ms),
                  -1 if lost == 100 else int(ms * 2.5), lost])
    if MOCK["cut"] in ("gw", "net"):
        return {"now": now, "down": True, "ntp": now - 4000, "ntp_ms": 12, "b": b,
                "o": [[now - 40, 40, MOCK["cut"], 1]]}
    return {"now": now, "down": False, "ntp": now - 4000, "ntp_ms": 12, "b": b,
            "o": [[now - 36300, 1210, "gw", 0], [now - 18200, 35, "net", 0]]}

PING = "PING 9.9.9.9 (9.9.9.9): 56 data bytes\n" + "".join(
    "64 bytes from 9.9.9.9: icmp_seq=%d ttl=57 time=%.1f ms\n" % (i, 8 + i % 3 / 10)
    for i in range(4)) + "\n4 packets transmitted, 4 packets received, 0.0% packet loss\n"
SCAN = "SSID                 BSSID              CHAN RATE  S:N     INT CAPS\n" + "".join(
    "%-20s 02:00:00:00:02:%02x %4d   54M %3d:0    100 EPS  RSN WME\n" % (n, i, c, q)
    for i, (n, c, q) in enumerate([
        ("Workshop", 11, 70), ("Neighbour with a long name", 11, 47), ("Cafe", 11, 43),
        ("Second floor", 8, 38), ("Printer", 7, 30), ("", 1, 22)]))
TOOL = {"running": False, "tool": "ping", "secs": 3, "pcap": 0, "out": PING}
# cut: none, wan (no address), gw or net (outage now); repeater: 0 or 1;
# setup: 1 = the questions of the first start
MOCK = {"cut": "none", "repeater": "0", "setup": os.environ.get("MOCK_SETUP", "0")}

# The update page: a real .spfw file is taken and its header shown, nothing
# is written.  MOCK_UPDATE=write (or another error name) lets it fail.
UPD = {"file": b"", "t": None, "ver": "NetBSD 11.1_STABLE (BCM63381_MD) #82: today",
       "down": 0}
FAIL = os.environ.get("MOCK_UPDATE")

def update_state():
    if UPD["t"] is None:
        return False, {}
    pct = int((time.time() - UPD["t"]) * 10)
    if FAIL and pct >= 50:
        return False, {"step": "error", "pct": "0", "error": FAIL, "old": "gone"}
    if pct >= 100:
        return False, {"step": "done", "pct": "100"}
    step = ("check" if pct < 5 else "fallback" if pct < 40 else
            "write" if pct < 62 else "verify" if pct < 97 else "head")
    return True, {"step": step, "pct": str(pct)}

def update_check():
    f = UPD["file"]
    if f[:8] != b"SPFWUPD1":
        return {"error": "format"}
    if hashlib.sha256(f[512:]).digest() != f[16:48]:
        return {"error": "sum"}
    text = lambda a, n: f[a:a + n].rstrip(b"\0").decode()
    return {"version": text(80, 64), "date": text(144, 32), "size": str(len(f))}

class Handler(http.server.BaseHTTPRequestHandler):
    def send(self, code, kind, body):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Security-Policy", CSP)
        self.end_headers()
        self.wfile.write(body)

    def json(self, code, obj):
        self.send(code, "application/json", json.dumps(obj).encode())

    def do_GET(self):
        if self.path == "/":
            with open(PAGE, "rb") as f:
                return self.send(200, "text/html; charset=utf-8", f.read())
        if not self.headers.get("X-Panel-Key"):
            return self.json(401, {"error": "key"})
        if self.path == "/api/status":
            return self.json(200, status())
        if self.path == "/api/tool":
            return self.json(200, TOOL)
        if self.path == "/api/watch":
            return self.json(200, watch())
        if self.path == "/api/update":
            if time.time() < UPD["down"]:
                return self.json(503, {})
            running, st = update_state()
            return self.json(200, {"running": running, "version": UPD["ver"],
                                   "next": "netbsd", "state": st})
        self.json(404, {"error": "not in the mock"})

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if self.path.startswith("/api/update/data/"):
            off = int(self.path.rsplit("/", 1)[1])
            UPD["file"] = UPD["file"][:off] + body
        elif self.path == "/api/update/check":
            return self.json(200, update_check())
        elif self.path == "/api/update/write":
            UPD["t"] = time.time()
        elif self.path == "/api/reboot" and update_state()[1].get("step") == "done":
            UPD.update(t=None, down=time.time() + 8, ver="NetBSD 11.1_STABLE (BCM63381_MD) #"
                       + update_check()["version"].split("#")[1] + ": later")
        elif self.path == "/api/tool":
            TOOL.update(tool="scan" if b"tool=scan" in body else "ping",
                        out=SCAN if b"tool=scan" in body else PING)
        elif self.path == "/api/label":
            q = urllib.parse.parse_qs(body.decode())
            return self.json(200, {"ssid": "NetBSD-EX01", "psk": q.get("psk", ["examp2ewpa23"])[0],
                                   "key": q.get("key", ["examp2ekey"])[0]})
        elif self.path == "/api/setup" or b"setup=done" in body:
            MOCK["setup"] = "0"
        elif self.path == "/api/mock":  # from the console: cut=net, repeater=1, ...
            MOCK.update(x.split("=") for x in body.decode().split("&"))
        self.json(200, {"saved": True})

    def log_message(self, *args):
        pass

if __name__ == "__main__":
    print("http://127.0.0.1:%d/  (any password)" % PORT, flush=True)
    http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()

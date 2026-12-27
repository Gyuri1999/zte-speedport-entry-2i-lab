#!/usr/bin/env python3
"""Run the watcher of rc.router for the access point without an uplink here,
with a clock and a radio of our own.

usage: python3 tools/test_fallback.py /path/to/netbsd/src
"""
import os, subprocess, sys, tempfile

s = open(sys.argv[1] + "/distrib/evbmips/bcm63381ramdisk/rc.router").read()
code = s[s.index("wifi_joined() {"):s.index("# Access point on interface $1")]

# net(t) says whether the network is there at second t, stations and panel
# are the people on our access point, wan is the cable
PRE = r'''
T=0 WIFI_IF=bnw0 AP=no CL=no
say() { echo "$T $*" >> log; }
sleep() {
	T=$((T + $1))
	[ $T -lt $END ] || command kill -9 $ME
	if eval "$PANEL"; then : > tmp/panel.seen; fi
	if eval "$WAN"; then echo state=up > tmp/wan.state; else echo state=down > tmp/wan.state; fi
}
ifconfig() {
	case "$*" in
	*scan) echo "scanned" ;;
	*) if [ $CL = yes ] && eval "$NET"; then echo "status: active"; else echo "status: no network"; fi ;;
	esac
}
sysctl() { eval "$STATIONS"; }
kill() { command kill "$@"; }
date() { echo now; }
stop() { :; }
wifi_down() { AP=no CL=no; [ -f tmp/wifi.busy ] || say NOTBUSY; }
wifi_ap() { AP=yes; say ap $1; [ -f tmp/wifi.fallback ] || say NOFLAG; }
wifi_client() { wifi_down; CL=yes; say client; [ ! -f tmp/wifi.fallback ] || say FLAG; }
'''
def run(end=4000, net="false", stations="echo 0", panel="false", wan="false",
        lan1=0):
    with tempfile.TemporaryDirectory() as d:
        os.mkdir(d + "/tmp"); os.mkdir(d + "/etc")
        open(d + "/etc/router.conf", "w").write("LAN1_PORTS=%d\n" % lan1)
        c = code.replace("/tmp/", "tmp/").replace("/etc/", "./etc/")
        open(d + "/t.sh", "w").write("ME=$$ END=%d LAN1_PORTS=%d\nNET='%s' STATIONS='%s' "
            "PANEL='%s' WAN='%s'\n" % (end, lan1, net, stations, panel, wan) + PRE + c +
            "\nCL=yes\nwifi_watch >/dev/null\n")
        o = subprocess.run(["sh", "t.sh"], cwd=d, capture_output=True, text=True, timeout=60)
        assert not [l for l in o.stderr.splitlines() if "illed" not in l and "Terminated" not in l], o.stderr
        ev = [l.split(" ", 1) for l in open(d + "/log")] if os.path.exists(d + "/log") else []
        return [(int(t), e.strip()) for t, e in ev]

r = run()
assert r[:4] == [(102, "ap bnw0"), (402, "client"), (504, "ap bnw0"), (804, "client")], r
# the network is there: nothing happens
assert run(net="true") == []
# away for three minutes after it was joined: stays a client
assert run(net="[ $T -lt 600 -o $T -gt 780 ]") == []
# away for good after it was joined: 4 minutes
r = run(net="[ $T -lt 600 ]"); assert 840 <= r[0][0] <= 860 and r[0][1] == "ap bnw0", r
# wrong passphrase: joined for one look in three, never for 30 s
r = run(net="[ $((T / 10 % 3)) = 0 ]"); assert r and r[0][0] <= 160, r
# back while we are an access point: joined at the next look, and it stays
assert run(net="[ $T -gt 200 ]") == [(102, "ap bnw0"), (402, "client")]
# somebody is on it: 10 minutes; at the dashboard: 30 minutes
r = run(stations="echo 1"); assert r[1] == (702, "client"), r
r = run(stations="echo 1", panel="true"); assert r[1] == (1902, "client"), r
# a dashboard open on the cable does not hold it back
r = run(panel="true"); assert r[1] == (402, "client"), r
# Internet from the WAN port: stays, until that is gone; not with lan1
assert run(wan="true") == [(102, "ap bnw0")]
r = run(wan="[ $T -lt 1000 ]"); assert r[1][1] == "client" and 1290 <= r[1][0] <= 1310, r
r = run(wan="true", lan1=1); assert r[1] == (402, "client"), r
print("access point without an uplink: all tests passed")

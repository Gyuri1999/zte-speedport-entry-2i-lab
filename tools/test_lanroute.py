#!/usr/bin/env python3
"""The LAN keeps its routes when the network of the uplink has the same
addresses, comes and goes: dhcpcd-hook and rc.router with a route table here.

usage: python3 tools/test_lanroute.py /path/to/netbsd/src
"""
import os, re, subprocess, sys, tempfile

D = sys.argv[1] + "/distrib/evbmips/bcm63381ramdisk/"
hook = open(D + "dhcpcd-hook").read()
rc = open(D + "rc.router").read()
fn = re.search(r"^lan_routes\(\) \{.*?^\}\n", rc, re.S | re.M).group(0)
up = re.search(r"^uplink\(\) \{.*?^\}\n", rc, re.S | re.M).group(0)
boot = rc[rc.index("mkdir -p /var/run\n"):]
assert boot.index("ifconfig $LAN_IF inet") < boot.index("lan_routes") < boot.index("dhcpcd -b")
assert not re.search(r"route delete.*/25|route delete.*\.128", rc + hook)

MOCK = r'''
route() { echo "$*" >> routes; }
sh() { :; }
sysctl() { :; }
sleep() { :; }
dhcpcd() { :; }
mknpf() { :; }
'''
def run(code, **env):
    with tempfile.TemporaryDirectory() as d:
        for n in ("tmp", "etc", "run"): os.mkdir(d + "/" + n)
        open(d + "/etc/router.conf", "w").write("LAN_IP=192.168.1.1\n")
        code = code.replace("/tmp/", "tmp/").replace("/etc/", "./etc/").replace("/var/run/", "run/")
        open(d + "/routes", "w").close()
        subprocess.run(["sh", "-c", MOCK + code], cwd=d, env=dict(os.environ, **env), check=True)
        st = d + "/tmp/wan.state"
        return open(d + "/routes").read().splitlines(), open(st).read() if os.path.exists(st) else ""

def bound(ifn, ip, gw):
    return run(hook, interface=ifn, reason="BOUND", new_ip_address=ip, new_routers=gw,
               new_domain_name_servers="9.9.9.9")

for i in ("wan0", "bnw0"):      # by cable and by Wi-Fi
    r, st = bound(i, "192.168.1.77", "192.168.1.254")
    assert "add -host 192.168.1.254 -iface 192.168.1.77" in r and "clash=yes" in st, (r, st)
    r, st = bound(i, "192.168.1.77", "192.168.1.1")
    assert r == [] and "clash=fatal" in st, (r, st)
    r, st = bound(i, "192.168.2.77", "192.168.2.1")
    assert r == [] and "clash=no" in st, (r, st)
r, _ = run("LAN_IP=192.168.1.1 WAN_IF=wan0 WIFI_IF=bnw0\n" + fn + up + "uplink wan0\n")
assert r == ["add -net 192.168.1.0/25 -iface 192.168.1.1",
             "add -net 192.168.1.128/25 -iface 192.168.1.1"], r
print("LAN routes: all tests passed")

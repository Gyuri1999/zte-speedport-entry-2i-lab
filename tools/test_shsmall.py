#!/usr/bin/env python3
"""The sh of the image is built with SMALL: its [ ] takes one expression, no
-a, -o or ( ).  Look for them in the scripts of the image, and run the choice
of the list of networks in "rc.router scan".

usage: python3 tools/test_shsmall.py /path/to/netbsd/src
"""
import re, subprocess, sys
D = sys.argv[1] + "/distrib/evbmips/bcm63381ramdisk/"
for f in ("rc.router", "dhcpcd-hook", "dot.profile"):
    t = re.sub(r"\\\n", " ", open(D + f).read())
    for m in re.finditer(r"(?<!\S)\[ (.*?) \](?=\s|;|$)", t, re.M):
        assert not re.search(r"(^| )(-a|-o|\\\(|\()( |$)", m.group(1)), (f, m.group(0))
s = open(D + "rc.router").read()
i = s.index("\tseen=no\n", s.index("\nscan)")); code = s[i:s.index('\t\techo "BEFORE-FALLBACK"', i)]
def run(fallback, setup, ap, saved):
    c = code.replace("/tmp/wifi.fallback", "/etc/hosts" if fallback else "/no").replace("/var/run/hostapd.pid", "/etc/hosts" if ap else "/no") \
        .replace("/tmp/wifi.scan", "/etc/hosts" if saved else "/no")
    return subprocess.run(["sh", "-c", "SETUP=%s\n%s\necho saved; else echo live; fi" % (setup, c)], capture_output=True, text=True).stdout.strip()
assert run(1, "done", 1, 1) == run(0, "new", 1, 1) == "saved"
assert run(0, "new", 0, 1) == run(0, "done", 1, 1) == run(0, "", 1, 1) == run(1, "done", 1, 0) == "live"
print("all right")

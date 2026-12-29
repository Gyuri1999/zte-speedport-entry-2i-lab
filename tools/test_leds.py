#!/usr/bin/env python3
"""LED states and the watch on the WAN cable (spwatch -l), and the change of
the LAN address (spwebd), run here.

usage: python3 tools/test_leds.py /path/to/netbsd/src
"""
import re, subprocess, sys, tempfile

D = sys.argv[1] + "/distrib/evbmips/bcm63381ramdisk/"
W = '#define main spwatch_main\n#include "%s"\n#undef main\n' % (D + "spwatch/spwatch.c") + r'''
#include <assert.h>
static void is(struct state s, int p, int i, int w, int l, int e) { int m[NLED]; led_modes(&s, m);
 assert(m[L_POWER] == p && m[L_INET] == i && m[L_WIFI] == w && m[L_LAN] == l && m[L_ERR] == e); }
int main(void) {
 is((struct state){ 0 }, ON, OFF, OFF, OFF, ON);
 is((struct state){ .uplink = 1, .up = 1, .ap = 1, .lan = 1 }, ON, ON, ON, ON, OFF);
 is((struct state){ .uplink = 1, .up = 1, .down = 1, .ap = 1, .lan = 1, .traffic = 1 }, ON, SLOW, ON, FAST, ON);
 is((struct state){ .uplink = 0, .up = 1, .ap = 1 }, ON, OFF, ON, OFF, ON);	/* cable out, address still there */
 is((struct state){ .client = 1 }, ON, OFF, SLOW, OFF, ON);
 is((struct state){ .client = 1, .joined = 1, .uplink = 1, .up = 1, .ap = 1 }, ON, ON, ON, OFF, OFF);
 is((struct state){ .ap = 1, .fallback = 1, .updating = 1 }, FAST, OFF, SLOW, OFF, ON);
 /* no cable at the start: nothing to tell */
 for (int k = 0; k < 9; k++) assert(wan_link(false, false) == 0);
 assert(wan_link(true, false) == 0);
 /* out for two seconds */
 assert(!wan_link(false, true) && !wan_link(false, true) && !wan_link(true, true));
 /* dhcpcd noticed it itself */
 assert(!wan_link(false, true)); for (int k = 0; k < 9; k++) assert(!wan_link(false, false)); assert(!wan_link(true, false));
 /* it did not: told once, and once when it is back */
 assert(!wan_link(false, true) && !wan_link(false, true) && wan_link(false, true) == 1);
 for (int k = 0; k < 9; k++) assert(!wan_link(false, false));
 assert(wan_link(true, false) == 2 && !wan_link(true, false));
 assert(!lan_cable("- - - -", 1) && lan_cable("100F - - -", 1) && !lan_cable("- 100F - -", 1) && lan_cable("- 100F - 10H", 1) && !lan_cable("", 1) && lan_cable("- - - 100F", -1));
 FILE *f = fopen("u.t", "w"); fputs("step=write\npct=50\n", f); fclose(f);
 assert(has("u.t", "step=write") && !has("u.t", "step=head") && !has("none", "x"));
 puts("LEDs"); return 0; }
'''
s = open(D + "spwebd/spwebd.c").read()
def cut(a, b):
    i = s.index(a); return s[i:s.index(b, i)]
code = cut("static void\nbput(", "static void __printflike") + cut("static char *\nreadfile(", "/* ---- status ---- */") \
    .replace("bprintf(&b,", "bpf(&b,") + cut("static bool\nvalid_ip(", "static bool\nnum(") + \
    cut('/* old prefix ("192', "/*\n * WireGuard VPN.").replace('"/etc/', '"')
P = r'''
#include <arpa/inet.h>
#include <assert.h>
#include <ctype.h>
#include <fcntl.h>
#include <limits.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#define MAXKV 96
#define CFG_MAXFILE 32768
#define WANSTATE "wan.state"
#define __arraycount(a) (sizeof(a) / sizeof((a)[0]))
struct buf { char *p; size_t len, cap; };
static const char *conffile = "router.conf"; static char last[99]; static int ran;
static void bput(struct buf *, const char *, size_t);
static void bpf(struct buf *b, const char *f, ...) { char *x; va_list a; va_start(a, f); int n = vasprintf(&x, f, a); va_end(a); bput(b, x, n); free(x); }
static void reply_err(int fd, int c, const char *e) { strcpy(last, e); }
static void reply_json(int fd, int c, const char *e) { strcpy(last, "ok"); }
static int run_rc(const char *c) { ran++; return 0; }
''' + code + r'''
static void put(const char *p, const char *d) { assert(writefile(p, d, 0644)); }
static const char *ip(const char *v) { struct kv f = { 0 }; kv_set(&f, "ip", v); api_lanip(0, &f); kv_free(&f); return last; }
static void same(const char *p, const char *d) { char *x = readfile(p, 9999); if (strcmp(x, d)) { printf("%s:\n%s", p, x); abort(); } free(x); }
static const char *led(const char *a, const char *b) { struct kv f = { 0 }; kv_set(&f, "power", a); kv_set(&f, "err", b); api_leds(0, &f); kv_free(&f); return last; }
int main(void) { struct kv c = { 0 };
 put("router.conf", "LAN_IP=192.168.1.1\nDHCP_RANGE=192.168.1.100-192.168.1.199\nLAN1_IP=192.168.3.1\nWIFI_SSID='my net'\n");
 put("wan.state", "state=up\nip=192.168.2.143\nrouter=192.168.2.1\n");
 put("dhcp.static", "02:00:00:00:00:01 192.168.1.50\n"); put("limits.conf", "192.168.1.50 1000 100\n192.168.1.7 1 1\n");
 put("fwd.conf", "tcp 1921 192.168.1.50 80\n"); put("npf.blocked", "192.168.1.9\n");
 assert(!strcmp(ip("192.168.2.1"), "wannet") && !strcmp(ip("192.168.3.9"), "lan1net") && !strcmp(ip("192.168.1.150"), "inrange"));
 assert(!strcmp(ip("8.8.8.8"), "private") && !strcmp(ip("192.168.10.0"), "private") && !strcmp(ip("172.32.0.1"), "private") && !strcmp(ip("x;y"), "invalid"));
 same("npf.blocked", "192.168.1.9\n");
 assert(!strcmp(ip("192.168.10.1"), "ok"));
 same("dhcp.static", "02:00:00:00:00:01 192.168.10.50\n"); same("limits.conf", "192.168.10.50 1000 100\n192.168.10.7 1 1\n");
 same("fwd.conf", "tcp 1921 192.168.10.50 80\n"); same("npf.blocked", "192.168.10.9\n");
 kv_load(&c, conffile); assert(!strcmp(kv_get(&c, "DHCP_RANGE"), "192.168.10.100-192.168.10.199") && !strcmp(kv_get(&c, "LAN_IP"), "192.168.10.1") && !strcmp(kv_get(&c, "WIFI_SSID"), "my net"));
 unlink("fwd.conf"); assert(!strcmp(ip("10.0.0.254"), "ok") && !strcmp(ip("172.16.5.1"), "ok") && !strcmp(ip("172.16.5.2"), "ok")); same("npf.blocked", "172.16.5.9\n");
 assert(!strcmp(led("33", "33"), "twice") && !strcmp(led("36", ""), "invalid") && ran == 0 && !strcmp(led("33", "42"), "ok") && ran == 1);
 kv_free(&c); kv_load(&c, conffile); assert(!strcmp(kv_get(&c, "LED_POWER"), "33") && !strcmp(kv_get(&c, "LED_LAN"), ""));
 puts("LAN address: all tests passed"); return 0; }
'''
# the address of the LAN must not go away with the last cable: the Wi-Fi uses it
E = open(sys.argv[1] + "/sys/arch/evbmips/bcm63381/bcmeth.c").read()
i = E.index("if_link_state_change(IFP(sc, i)")
assert re.search(r"if \(i == IF_LAN\)\s+up = true;", E[i - 900:i])
# sysctl setup functions run before callout_startup(): #128 did not start
K = sys.argv[1] + "/sys/arch/evbmips/bcm63381/"
for n in ("bcmled.c", "ifgw.c", "machdep.c"):
    for f in re.findall(r"^SYSCTL_SETUP\(.*?^\}", open(K + n).read(), re.S | re.M):
        assert not re.search(r"\b(callout|mutex|cv|softint|workqueue|kthread|kmem|malloc|pool)_\w+\(", f), n
rc = open(D + "rc.router").read()
sedl = re.search(r's,192\\\.168\\\.1\\\.0/24,\$\{LAN_IP%\.\*\}\.0/24,', rc); assert sedl
for n, c in (("w", W), ("p", P)):
    with tempfile.TemporaryDirectory() as t:
        open(t + "/t.c", "w").write(c)
        subprocess.check_call(["cc", "-w", "-fsanitize=address,undefined", "-o", t + "/t", t + "/t.c"])
        subprocess.check_call([t + "/t"], cwd=t)

#!/usr/bin/env python3
"""Run the list of Wi-Fi networks of spwebd here: old file with one network,
order, new passphrase, more than eight, quotes in a passphrase, removal.

usage: python3 tools/test_upnets.py /path/to/netbsd/src
"""
import subprocess, sys, tempfile
s = open(sys.argv[1] + "/distrib/evbmips/bcm63381ramdisk/spwebd/spwebd.c").read()
def cut(a, b):
    i = s.index(a); return s[i:s.index(b, i)]
code = cut("/*\n * The networks the Wi-Fi may join", "static void\nstatus_wifi(") + \
    cut("/* this network first;", "/* forget one of the networks */")
C = r'''
#include <assert.h>
#include <errno.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
#include <unistd.h>
#define explicit_memset(p,c,n) memset(p,c,n)
struct buf { char *p; size_t len, cap; };
static void bprintf(struct buf *b, const char *f, ...) { va_list a; char *x; va_start(a, f); int n = vasprintf(&x, f, a); va_end(a);
 b->p = realloc(b->p, b->len + n + 1); memcpy(b->p + b->len, x, n + 1); b->len += n; free(x); }
static char *readfile(const char *p, size_t m) { FILE *f = fopen(p, "r"); if (!f) return NULL; char *b = calloc(1, m + 1); fread(b, 1, m, f); fclose(f); return b; }
static bool writefile(const char *p, const char *d, int m) { FILE *f = fopen(p, "w"); fputs(d, f); fclose(f); return true; }
static const char *upconf = "up.conf", *upssidfile = "up.ssid";
''' + code + r'''
int main(void) { struct upnet t[MAXUPNET]; char n[40], p[40];
 assert(upnets_load(t) == 0); assert(!upconf_save("none", NULL));
 writefile(upconf, "network={\n\tssid=486f6d6520\n\tscan_ssid=1\n\tkey_mgmt=WPA-PSK\n\tproto=RSN\n\tpsk=\"old\"pass\\1\"\n}\n", 0);
 assert(upnets_load(t) == 1 && !strcmp(t[0].ssid, "Home ") && !strcmp(t[0].psk, "old\"pass\\1"));
 assert(upconf_save("Phone", "secret-12")); assert(upnets_load(t) == 2 && !strcmp(t[0].ssid, "Phone") && !strcmp(t[1].psk, "old\"pass\\1"));
 assert(upconf_save("Home ", NULL)); assert(upnets_load(t) == 2 && !strcmp(t[0].ssid, "Home ") && !strcmp(t[1].psk, "secret-12"));
 assert(!strcmp(readfile(upssidfile, 64), "Home \n")); assert(strstr(readfile(upconf, 8192), "\tpriority=2\n"));
 assert(upconf_save("Home ", "newnewnew")); assert(upnets_load(t) == 2 && !strcmp(t[0].psk, "newnewnew"));
 for (int i = 0; i < 9; i++) { sprintf(n, "net-%d", i); sprintf(p, "password%d", i); assert(upconf_save(n, p)); }
 assert(upnets_load(t) == 8 && !strcmp(t[0].ssid, "net-8") && !strcmp(t[7].ssid, "net-1") && !strcmp(t[7].psk, "password1"));
 memset(n, 'x', 32); n[32] = 0; char q[64]; memset(q, 'y', 63); q[63] = 0; assert(upconf_save(n, q)); assert(upnets_load(t) == 8 && !strcmp(t[0].ssid, n) && !strcmp(t[0].psk, q));
 assert(upnets_save(t, 0) && upnets_load(t) == 0 && access(upssidfile, F_OK) != 0);
 puts("all right"); return 0; }
'''
with tempfile.TemporaryDirectory() as t:
    open(t + "/t.c", "w").write(C)
    subprocess.check_call(["cc", "-w", "-fsanitize=address,undefined", "-o", t + "/t", t + "/t.c"])
    sys.exit(subprocess.call([t + "/t"], cwd=t))

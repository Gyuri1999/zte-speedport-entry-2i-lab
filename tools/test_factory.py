#!/usr/bin/env python3
"""Run the factory record of spwebd (label) and its reset button here, with
a file as the flash: made, read back, damaged, applied; the button held,
let go, stuck.

usage: python3 tools/test_factory.py /path/to/netbsd/src
"""
import subprocess, sys, tempfile
D = sys.argv[1] + "/distrib/evbmips/bcm63381ramdisk/"
s = open(D + "spwebd/spwebd.c").read()
def cut(t, a, b):
    i = t.index(a); return t[i:t.index(b, i)]
code = cut(s, "struct kv {", "static int\nhexval(") + cut(s, "static bool\nconf_save(", "/* ---- status ---- */") + \
    cut(s, "static uint32_t\ncfg_crc(", "static void\ncfg_pack(") + \
    cut(s, "#define FACT_BLOCK", "static bool\nlan_mac(") + cut(s, "/* spwebd -F:", "static void\napi_setup(")
button = cut(open(D + "spwatch/spwatch.c").read(), "static int\nreset_held(", "/*\n * Is there a cable")
C = r'''
#include <assert.h>
#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
#include <unistd.h>
#define explicit_memset(p,c,n) memset(p,c,n)
#define __arraycount(a) (sizeof(a)/sizeof(*(a)))
#define MAXKV 96
#define FLASH_DEV "flash"
#define FLASH_BLOCK 131072
#define FLASH_PAGE 2048
static const int flash_blocks[2] = { 896, 897 };
static const char *conffile = "router.conf", *keyfile = "key", *pskfile = "psk";
struct buf { char *p; size_t len, cap; };
static void bput(struct buf *b, const char *s, size_t n) { b->p = realloc(b->p, b->len + n + 1); memcpy(b->p + b->len, s, n); b->len += n; b->p[b->len] = 0; }
static void bprintf(struct buf *b, const char *f, ...) { va_list a; char *x; va_start(a, f); int n = vasprintf(&x, f, a); va_end(a); bput(b, x, n); free(x); }
static char *readfile(const char *p, size_t m) { FILE *f = fopen(p, "r"); if (!f) return NULL; char *b = calloc(1, m + 1); fread(b, 1, m, f); fclose(f); return b; }
static bool writefile(const char *p, const char *d, int m) { FILE *f = fopen(p, "w"); fputs(d, f); fclose(f); return true; }
static int nerase, erased[9];
static int fake_sysctl(const char *n, void *o, size_t *ol, const void *v, size_t l) { char ff[4096]; int b = *(const int *)v, fd = open("flash", O_WRONLY);
 assert(!strcmp(n, "hw.bcmnand.erase") && b >= 896 && b <= 959); erased[nerase++] = b; memset(ff, 0xff, sizeof ff);
 for (int i = 0; i < FLASH_BLOCK; i += 4096) pwrite(fd, ff, 4096, (off_t)b * FLASH_BLOCK + i); close(fd); return 0; }
#define sysctlbyname fake_sysctl
''' + code + button + r'''
int main(void) {
 struct factory f, g; u_char mac[6] = { 2, 0, 0, 0, 0xab, 0x0c }; int one = 898, fd = open("flash", O_RDWR | O_CREAT, 0600);
 assert(ftruncate(fd, 960L * FLASH_BLOCK) == 0); assert(fact_read(fd, &f) == 0);
 fake_sysctl("hw.bcmnand.erase", 0, 0, &one, 4); assert(fact_read(fd, &f) == 0);
 assert(!strcmp(fact_apply(), "no label"));
 fact_make(&f, mac); assert(!strcmp(f.ssid, "NetBSD-AB0C") && strlen(f.psk) == 12 && strlen(f.key) == 10);
 fact_make(&g, mac); assert(strcmp(f.psk, g.psk) && strcmp(f.key, g.key));
 for (int i = 0; i < 2000; i++) { fact_make(&g, mac); assert(!strpbrk(g.psk, "01oil") && !strpbrk(g.key, "01oil")); }
 assert(fact_write(fd, &f) == NULL); memset(&g, 0, sizeof g); assert(fact_read(fd, &g) == 1 && !memcmp(f.psk, g.psk, 13) && !strcmp(f.key, g.key));
 writefile("router.conf", "# x\nSETUP=done\nWIFI_ON=no\nWIFI_MODE=repeater\nWIFI_SSID='a b'\nLAN_IP=192.168.1.1\n", 0);
 assert(fact_apply() == NULL); char *c = readfile("router.conf", 4096);
 assert(strstr(c, "SETUP=new\n") && strstr(c, "WIFI_ON=yes\n") && strstr(c, "WIFI_MODE=ap\n") && strstr(c, "WIFI_SSID=NetBSD-AB0C\n") && strstr(c, "LAN_IP=192.168.1.1\n"));
 assert(!strncmp(readfile("psk", 99), f.psk, 12) && !strncmp(readfile("key", 99), f.key, 10));
 nerase = 0; assert(flash_forget() == NULL && nerase == 2 && erased[0] == 896 && erased[1] == 897); assert(fact_read(fd, &g) == 1);
 for (off_t k = 0; k < 80; k++) { char x, y; off_t at = 898L * FLASH_BLOCK + k; pread(fd, &x, 1, at); y = x ^ 4; pwrite(fd, &y, 1, at); int r = fact_read(fd, &g); assert(r == 0 || (r == 1 && k > 68)); pwrite(fd, &x, 1, at); }
 char was[64], l63[65]; strcpy(was, f.psk); memset(l63, 'z', 64); l63[64] = 0;
 assert(!strcmp(fact_choose(&f, "short", "goodkey"), "psklen") && !strcmp(f.psk, was)); assert(!strcmp(fact_choose(&f, l63, NULL), "psklen"));
 assert(!strcmp(fact_choose(&f, "goodpass1", "a b c d"), "chars") && !strcmp(f.psk, was)); assert(!strcmp(fact_choose(&f, "tab\there12", ""), "pskchars")); assert(!strcmp(fact_choose(&f, "", "five5"), "length"));
 assert(!fact_choose(&f, "", "key=with=eq") && !strcmp(f.psk, was)); assert(!fact_choose(&f, "a=b c;d\\\"#'", NULL)); assert(!fact_write(fd, &f) && fact_read(fd, &g) == 1 && !strcmp(g.psk, "a=b c;d\\\"#'") && !strcmp(g.key, "key=with=eq"));
 l63[63] = 0; assert(!fact_choose(&f, l63, NULL) && !fact_write(fd, &f) && fact_read(fd, &g) == 1 && !strcmp(g.psk, l63));
 int i, n;
 for (i = 0; i < 50; i++) assert(reset_held(true) == 0);		/* stuck since the start */
 assert(reset_held(false) == 0);
 for (i = 1; i < 10; i++) assert(reset_held(true) == (i >= 3)); assert(reset_held(false) == 0);	/* let go in time */
 for (i = n = 0; i < 60; i++) n += reset_held(true) == 2; assert(n == 1);
 return 0; }
'''
with tempfile.TemporaryDirectory() as t:
    open(t + "/t.c", "w").write(C)
    subprocess.check_call(["cc", "-w", "-fsanitize=address,undefined", "-o", t + "/t", t + "/t.c"])
    subprocess.check_call([t + "/t"], cwd=t)
print("all right")

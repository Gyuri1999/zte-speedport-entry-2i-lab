#!/usr/bin/env python3
"""The counting of the ESP32's log (tools/esp32_screen/night.h), run here."""
import os, subprocess, tempfile
H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "esp32_screen")
C = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdlib.h>
#include "night.h"
static bool feed(const char *s, char *out, size_t n) { static char b[400]; size_t l = 0; bool r = false; for (; *s; s++) if (console_char(*s, b, n, &l)) { strcpy(out, b); r = true; } return r; }
int main(void) { Probe p = { .name = "router" }; char b[100] = ""; uint32_t t = 1000;
 for (int i = 0; i < 100; i++, t += 1000) assert(probe_add(&p, true, i % 2 ? 2 : 4, t, b, 100) == 0);
 assert(!probe_add(&p, false, 0, t, b, 100)); t += 1000; assert(!probe_add(&p, false, 0, t, b, 100)); t += 1000;	/* two: no outage */
 assert(!probe_add(&p, true, 50, t, b, 100) && p.outages == 0); t += 1000;
 assert(!probe_add(&p, false, 0, t, b, 100)); t += 1000; assert(!probe_add(&p, false, 0, t, b, 100)); t += 1000;
 assert(probe_add(&p, false, 0, t, b, 100) == 1 && strstr(b, "ΔΙΑΚΟΠΗ")); t += 1000;
 for (int i = 0; i < 27; i++, t += 1000) assert(!probe_add(&p, false, 0, t, b, 100));	/* said once */
 assert(probe_add(&p, true, 3, t, b, 100) == 2 && strstr(b, "30 s")); assert(p.outages == 1 && p.outms == 30000);
 probe_line(&p, b, 100); assert(!strcmp(b, "router 134/32 3/50ms")); assert(p.sent == 0 && p.all == 134 && p.alllost == 32);
 probe_line(&p, b, 100); assert(!strcmp(b, "router 0/0 0/0ms"));
 /* the clock of the ESP32 runs over after 49 days */
 Probe q = { .name = "x" }; for (uint32_t k = 0; k < 3; k++) probe_add(&q, false, 0, 0xfffffc18u + k * 1000, b, 100); assert(probe_add(&q, true, 1, 0xfffffc18u + 9000, b, 100) == 2 && strstr(b, "9 s"));
 char l[60]; assert(feed("[[[ [   1.0000000] panic: trap\r\n", l, 60)); assert(strstr(l, "panic: trap"));
 assert(feed("[[ 617.80] bcmeth0: port 3 (wan0) link down\r\n", l, 60) && strstr(l, "port 3 (wan0) link down"));
 assert(!feed("[  5.98] irqdbg: ticks 500 nintr 701\r\n", l, 60)); assert(!feed("\r\n\r\n", l, 60));
 char z[400]; memset(z, 'a', 390); strcpy(z + 390, "panic\n"); feed(z, l, 60);	/* longer than the buffer */
 puts("log of the ESP32: all tests passed"); return 0; }
'''
with tempfile.TemporaryDirectory() as t:
    open(t + "/t.c", "w").write(C)
    subprocess.check_call(["cc", "-Wall", "-Wno-unused-function", "-Wno-parentheses", "-Wno-logical-op-parentheses", "-fsanitize=address,undefined", "-I" + H, "-o", t + "/t", t + "/t.c"])
    subprocess.check_call([t + "/t"])

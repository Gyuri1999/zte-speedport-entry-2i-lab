#!/usr/bin/env python3
"""Run parts of spwatch here: outages and buckets, the clock being set in
between, answers to the echo requests, SNTP answers (good and forged).

usage: python3 tools/test_spwatch.py /path/to/netbsd/src
"""
import json, subprocess, sys, tempfile
src = sys.argv[1] + "/distrib/evbmips/bcm63381ramdisk/spwatch/spwatch.c"
C = '#define main spwatch_main\n#include "%s"\n#undef main\n' % src + r'''
#include <assert.h>
static void put32(uint8_t *p, uint32_t v) { p[0]=v>>24; p[1]=v>>16; p[2]=v>>8; p[3]=v; }
int main(void) {
 time_t t = 1000; int i;
 for (i = 0; i < 10; i++, t += 5) record(t, -1, 2, 0, false, false);	/* starting: not counted */
 assert(nout == 0 && fails == 0);
 for (i = 0; i < 100; i++, t += 5) record(t, 100 + i % 2 * 100, 2, 2, true, true);
 record(t, -1, 2, 0, true, true); t += 5; record(t, 100, 2, 1, true, true); t += 5;	/* one miss: no outage */
 assert(nout == 0);
 for (i = 0; i < 12; i++, t += 5) record(t, -1, 2, 0, true, true);
 assert(nout == 1 && !strcmp(outs[0].kind, "net") && fails == 12);
 record(t, 150, 2, 2, true, true); assert(outs[0].end - outs[0].start == 60 && fails == 0); t += 5;
 for (i = 0; i < 4; i++, t += 5) record(t, -1, 2, 0, true, false);
 assert(nout == 2 && !strcmp(outs[1].kind, "gw") && outs[1].end == 0);
 output(stdout, t, 1800000000);
 /* the clock is set: everything moves with it */
 output(stdout, t, 1800009999);
 for (i = 0; i < 60; i++) { t += 5; record(t, 100, 2, 2, true, true); for (int k = 0; k < 3; k++) { t += 5; record(t, -1, 2, 0, false, false); } }
 assert(nout == 62); output(stdout, t, 1800000000);
 t += 90000; record(t, 100, 2, 2, true, true); output(stdout, t, 1800000000);	/* a day later: old ones gone */

 uint8_t ck[8] = "abcdefg", ip[36] = { 0x45 }; ip[20] = 0; ip[27] = 7; memcpy(ip + 28, ck, 8);
 assert(ping_match(ip, 36, 7, ck)); assert(!ping_match(ip, 36, 8, ck)); assert(!ping_match(ip, 35, 7, ck));
 ip[20] = 3; assert(!ping_match(ip, 36, 7, ck)); ip[20] = 0; ip[30]++; assert(!ping_match(ip, 36, 7, ck));
 ip[0] = 0x4f; assert(!ping_match(ip, 36, 7, ck));
 uint8_t rq[16] = { 8, 0, 0, 0, 1, 2, 3, 4 }; uint16_t c = cksum(rq, 16); rq[2] = c >> 8; rq[3] = c; assert(cksum(rq, 16) == 0);

 uint8_t tx[8] = "RANDOM1", n[48] = { 0x24, 2 }; int64_t off; const uint32_t T = 1800000000U;
 memcpy(n + 24, tx, 8); put32(n + 32, T + NTP_UNIX); put32(n + 40, T + NTP_UNIX); put32(n + 36, 1U << 31); put32(n + 44, 1U << 31);
 assert(ntp_parse(n, 48, tx, 1000000, 1200000, &off)); assert(off == (int64_t)T * 1000000 + 500000 - 1100000);
 assert(!ntp_parse(n, 47, tx, 0, 0, &off)); n[24]++; assert(!ntp_parse(n, 48, tx, 0, 0, &off)); n[24]--;
 n[1] = 0; assert(!ntp_parse(n, 48, tx, 0, 0, &off)); n[1] = 2; n[0] = 0xe4; assert(!ntp_parse(n, 48, tx, 0, 0, &off)); n[0] = 0x24;
 put32(n + 32, 1500000000U + NTP_UNIX); assert(!ntp_parse(n, 48, tx, 0, 0, &off));
 put32(n + 32, 100000000); put32(n + 40, 100000000);	/* after 2036 */
 assert(ntp_parse(n, 48, tx, 0, 0, &off) && off / 1000000 == 100000000LL + (1LL << 32) - NTP_UNIX);
 FILE *f = fopen("wan.t", "w"); fputs("state=up\nsince=1000\nip=1.2.3.4\n", f); fclose(f); move_since("wan.t", 500);
 char b[99] = ""; f = fopen("wan.t", "r"); b[fread(b, 1, 98, f)] = 0; assert(!strcmp(b, "state=up\nsince=1500\nip=1.2.3.4\n"));
 return 0; }
'''
with tempfile.TemporaryDirectory() as t:
    open(t + "/t.c", "w").write(C)
    subprocess.check_call(["cc", "-Wall", "-Wno-deprecated-declarations", "-fsanitize=address,undefined", "-o", t + "/t", t + "/t.c"])
    out = subprocess.run([t + "/t"], cwd=t, stdout=subprocess.PIPE, check=True).stdout.decode()
a, b, c, d = map(json.loads, out.splitlines())
assert a["down"] is False or a["down"] is True
assert [x[2:] for x in a["o"]] == [["net", 0], ["gw", 1]]
assert a["b"][0][1] == 150 and a["b"][0][2] == 200, a["b"]
assert all(y[0] - x[0] == 9999 for x, y in zip(a["b"], b["b"])) and b["o"][0][0] - a["o"][0][0] == 9999
assert len(c["o"]) == 50 and len(d["b"]) == 1
print("all right")

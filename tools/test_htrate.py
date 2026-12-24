#!/usr/bin/env python3
"""Test the 802.11n rate control of if_bnw.c on this computer.

    test_htrate.py path/to/netbsd/src

The driver's own functions run against made-up channels, each given as the
share of frames acknowledged at once for MCS 0 to 7.  After 30 seconds the
chosen rate must deliver nearly as much as the best one.
"""
import os, re, subprocess, sys, tempfile

if len(sys.argv) != 2:
    sys.exit(__doc__)
T = open(os.path.join(sys.argv[1],
                      'sys/arch/evbmips/bcm63381/if_bnw.c')).read()


def cut(pat):
    m = re.search(pat, T, re.S | re.M)
    assert m, pat
    return m.group(0)


node = re.search(r'\tuint8_t\t\t\tbn_mcs;.*?bn_htprob\[8\];', T, re.S).group(0)
table = cut(r'^static const struct bnw_mcs \{.*?^\};\n')
funcs = ''.join(cut(r'^static [^\n;]*\n' + n + r'\([^;{]*\)\n\{.*?^\}\n')
                for n in ('bnw_ht_next', 'bnw_ht_speed', 'bnw_ht_choose'))
C = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/param.h>
#define BNW_NMCS 8
struct bnw_node {
''' + node + '\n};\n' + table + funcs + r'''
static const struct { const char *name; int max, ok[8]; } ch[] = {
	{ "clean",		7, { 98, 98, 97, 97, 96, 95, 93, 90 } },
	{ "busy, as measured",	7, { 79, 70, 60, 55, 60, 52, 48, 43 } },
	{ "far",		7, { 90, 80, 40, 10, 0, 0, 0, 0 } },
	{ "very far",		7, { 60, 5, 0, 0, 0, 0, 0, 0 } },
	{ "middle",		7, { 95, 95, 93, 90, 80, 30, 10, 2 } },
	{ "station up to MCS 4", 4, { 95, 95, 95, 95, 95, 0, 0, 0 } },
};
int main(void)
{
	for (unsigned c = 0; c < sizeof(ch) / sizeof(ch[0]); c++)
	for (int fps = 40; fps <= 2000; fps *= 7) {
		struct bnw_node n; double best = 0, got = 0; int secs = 60, frames = 0;
		memset(&n, 0, sizeof(n)); n.bn_mcs = 3; n.bn_maxmcs = ch[c].max;
#define SPEED(m) (ch[c].ok[m] * 10.0 / (150 + 48000.0 / bnw_mcs[m].ndbps))
		for (int i = 0; i <= n.bn_maxmcs; i++) best = MAX(best, SPEED(i));
		for (int s = 0; s < secs; s++) {
			for (int f = 0; f < fps; f++) {
				int m = bnw_ht_next(&n);
				assert(m >= 0 && m <= n.bn_maxmcs);
				n.bn_htcnt[m]++; n.bn_htok[m] += random() % 100 < ch[c].ok[m];
				if (s >= secs / 2) { got += SPEED(m); frames++; }
			}
			bnw_ht_choose(&n);
			assert(n.bn_mcs <= n.bn_maxmcs);
		}
		got /= frames;
		printf("%-20s %4d frames/s: MCS %d, %3.0f %% of the best\n",
		    ch[c].name, fps, n.bn_mcs, 100 * got / best);
		assert(got > 0.8 * best);
	}
	puts("rate control: all tests passed");
	return 0;
}
'''
with tempfile.TemporaryDirectory() as d:
    c = os.path.join(d, 't.c')
    open(c, 'w').write(C)
    subprocess.run(['cc', '-g', '-O1', '-Wall', '-fsanitize=address,undefined',
                    '-fno-sanitize-recover=undefined', '-o', c[:-2], c], check=True)
    sys.exit(subprocess.run([c[:-2]]).returncode)

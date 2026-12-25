#!/usr/bin/env python3
"""Test which interface of if_bnw.c gets a received frame in repeater mode.

    test_repeater.py path/to/netbsd/src

bnw_rx_ic() is taken out of the driver and compiled here.  bnw0 is a
station of the network UP, bnw1 an access point; both have the address ME.
"""
import os, re, subprocess, sys, tempfile

SRC = sys.argv[1]
drv = open(os.path.join(SRC, 'sys/arch/evbmips/bcm63381/if_bnw.c')).read()
fn = re.search(r'^static struct ieee80211com \*\nbnw_rx_ic\(.*?^\}\n', drv,
               re.S | re.M).group(0)
hdr = open(os.path.join(SRC, 'sys/net80211/ieee80211.h')).read()
defs = '\n'.join(re.findall(r'^#define\s+IEEE80211_FC[01]_\w+\s+0x\w+', hdr, re.M))
C = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
''' + defs + r'''
#define IEEE80211_ADDR_EQ(a, b) (memcmp(a, b, 6) == 0)
struct ieee80211_frame_min { uint8_t i_fc[2], i_dur[2], i_addr1[6], i_addr2[6]; };
struct ieee80211_node { uint8_t ni_bssid[6]; };
struct ieee80211com { struct ieee80211_node *ic_bss; };
struct bnw_softc { bool sc_apon; struct ieee80211com sc_ic, sc_apic; };
''' + fn + r'''
static struct ieee80211_node up = { "\2UPUPU" };
static struct bnw_softc sc = { true, { &up }, { 0 } };
static int who(int fc0, int fc1, const char *from)
{
	struct ieee80211_frame_min w = { { fc0, fc1 } };
	memcpy(w.i_addr2, from, 6);
	return bnw_rx_ic(&sc, &w) == &sc.sc_apic;
}
int main(void)
{
	const char *UP = "\2UPUPU", *STA = "\2STAST", *NB = "\2NEIGH";
	/* data, with and without QoS, encrypted or not */
	for (int q = 0; q <= 0x80; q += 0x80) for (int p = 0; p <= 0x40; p += 0x40) {
		assert(who(0x08 | q, 0x01 | p, STA) == 1);	/* to the DS */
		assert(who(0x08 | q, 0x02 | p, UP) == 0);	/* from it */
	}
	/* requests to an access point, whoever sends them */
	assert(who(0x00, 0, STA) && who(0x20, 0, STA) && who(0x40, 0, NB));
	/* answers and beacons, for the station */
	assert(!who(0x10, 0, UP) && !who(0x30, 0, UP) && !who(0x50, 0, UP));
	assert(!who(0x80, 0, UP) && !who(0x80, 0, NB) && !who(0x50, 0, NB));
	/* disassoc, auth, deauth, action, BAR, PS-Poll: by the sender */
	int both[] = { 0xa0, 0xb0, 0xc0, 0xd0, 0x84, 0xa4 };
	for (int i = 0; i < 6; i++) {
		assert(who(both[i], 0, STA) == 1);
		assert(who(both[i], 0, UP) == 0);
	}
	/* one role: everything is bnw0's */
	sc.sc_apon = false;
	assert(!who(0x08, 1, STA) && !who(0x40, 0, STA) && !who(0xb0, 0, STA));
	puts("repeater, received frames: all tests passed");
}
'''
with tempfile.TemporaryDirectory() as t:
    open(t + '/t.c', 'w').write(C)
    subprocess.run(['cc', '-Wall', '-Werror', '-fsanitize=address,undefined',
                    '-o', t + '/t', t + '/t.c'], check=True)
    subprocess.run([t + '/t'], check=True)

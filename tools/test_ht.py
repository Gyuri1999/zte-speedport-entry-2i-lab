#!/usr/bin/env python3
"""Test the 802.11n parts of the NetBSD port on this computer.

  python3 tools/test_ht.py /path/to/netbsd/src

Takes ieee80211_input_amsdu() and the MCS table, PLCP and L-SIG functions out
of the kernel sources and runs them under ASan/UBSan with a small replacement
for mbufs: correct A-MSDUs, wrong ones, and random data.
"""
import os, re, subprocess, sys, tempfile

if len(sys.argv) != 2:
    sys.exit(__doc__)
SRC = sys.argv[1]


def function(path, name):
    text = open(os.path.join(SRC, path)).read()
    m = re.search(r'^static [^\n;]*\n' + name + r'\([^;{]*\)\n\{.*?^\}\n',
                  text, re.S | re.M)
    assert m, name
    return m.group(0)


drv = 'sys/arch/evbmips/bcm63381/if_bnw.c'
table = re.search(r'^static const struct bnw_mcs \{.*?^\};\n',
                  open(os.path.join(SRC, drv)).read(), re.S | re.M).group(0)

C = r'''
#include <arpa/inet.h>
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t u_int8_t;
#define __packed __attribute__((__packed__))
#define MCLBYTES 2048
#define MHLEN 200
#define M_EXT 1
#define LLC_SNAP_LSAP 0xaa
#define LLC_UI 3
#define IEEE80211_M_HOSTAP 6
#define BNW_NMCS 8
#define BNW_PLCP_LEN 6
#define roundup(x, y) ((((x) + ((y) - 1)) / (y)) * (y))
#undef howmany
#define howmany(x, y) (((x) + ((y) - 1)) / (y))
struct ether_header { uint8_t ether_dhost[6], ether_shost[6];
    uint16_t ether_type; } __packed;
struct ifnet { int in, err; };
/* one exactly sized heap block per mbuf, so that ASan sees every overrun */
struct mbuf { uint8_t *m_data, *base; int m_len, m_flags;
    struct { int len; } m_pkthdr; };
struct ieee80211_node { uint8_t ni_macaddr[6]; };
struct ieee80211com { struct ifnet *ic_ifp; int ic_opmode;
    struct { int is_rx_decap; } ic_stats; };
static int live, delivered; static uint8_t got[64][2100]; static int gotlen[64];
static struct mbuf *mget(int size) { struct mbuf *m = calloc(1, sizeof *m);
    m->base = m->m_data = malloc(size); live++; return m; }
static void m_freem(struct mbuf *m) { if (m) { free(m->base); free(m); live--; } }
#define MGETHDR(m, a, b) ((m) = mget(MHLEN))
#define MCLGET(m, a) do { free((m)->base); (m)->base = (m)->m_data = \
    malloc(MCLBYTES); (m)->m_flags |= M_EXT; } while (0)
#define mtod(m, t) ((t)(m)->m_data)
static void m_copydata(struct mbuf *m, int off, int len, void *p) {
    assert(off >= 0 && len >= 0 && off + len <= m->m_pkthdr.len);
    memcpy(p, m->m_data + off, len); }
#define IEEE80211_ADDR_EQ(a, b) (memcmp(a, b, 6) == 0)
#define IEEE80211_NODE_STAT(ni, s) ((void)0)
#define IEEE80211_NODE_STAT_ADD(ni, s, v) ((void)0)
#define if_ierrors err
#define if_ipackets in
#define if_statinc(i, f) ((i)->f++)
#define m_set_rcvif(m, i) ((void)0)
static int ieee80211_msdu_check(struct ieee80211com *ic,
    struct ieee80211_node *ni, const struct mbuf *m, bool e)
    { assert(m->m_len >= 14); return 0; }
static void ieee80211_deliver_data(struct ieee80211com *ic,
    struct ieee80211_node *ni, struct mbuf *m) {
    assert(m->m_len == m->m_pkthdr.len && delivered < 64);
    assert((m->m_data - m->base) == 2);
    memcpy(got[delivered], m->m_data, m->m_len); gotlen[delivered++] = m->m_len;
    m_freem(m); }
static void le16enc(void *p, uint16_t v)
    { ((uint8_t *)p)[0] = v; ((uint8_t *)p)[1] = v >> 8; }
''' + function('sys/net80211/ieee80211_input.c', 'ieee80211_input_amsdu') \
    + table + function(drv, 'bnw_plcp_ht') + function(drv, 'bnw_lsig_len') + r'''
static struct ifnet ifn;
static struct ieee80211com ic = { &ifn, IEEE80211_M_HOSTAP };
static struct ieee80211_node ni = { { 2, 0, 0, 0, 0, 9 } };
static uint8_t f[4096]; static int flen;

static void part(int n, int ip, int last) {	/* n: bytes after the header */
	int start = flen;
	memcpy(f + flen, "\1\2\3\4\5\6", 6); memcpy(f + flen + 6, ni.ni_macaddr, 6);
	int l = n + (ip ? 8 : 0); f[flen + 12] = l >> 8; f[flen + 13] = l; flen += 14;
	if (ip) { memcpy(f + flen, "\xaa\xaa\3\0\0\0\x08\0", 8); flen += 8; }
	for (int i = 0; i < n; i++) f[flen++] = i * 7 + n;
	while (!last && (flen - start) % 4) f[flen++] = 0; }
static void run(void) { struct mbuf *m = mget(flen);
	memcpy(m->m_data, f, flen); m->m_len = m->m_pkthdr.len = flen;
	delivered = ifn.in = ifn.err = 0;
	ieee80211_input_amsdu(&ic, &ni, m, 26, true); assert(live == 0); }
static void check(int i, int n) { assert(gotlen[i] == 14 + n);
	assert(got[i][12] == 8 && got[i][13] == 0);
	for (int j = 0; j < n; j++) assert(got[i][14 + j] == (uint8_t)(j * 7 + n)); }

int main(void) {
	flen = 26; part(1500, 1, 0); part(41, 1, 0); part(1500, 1, 1); run();
	assert(delivered == 3 && ifn.err == 0);
	check(0, 1500); check(1, 41); check(2, 1500);
	flen = 26; part(60, 0, 1); run();		/* 802.3 length kept */
	assert(delivered == 1 && got[0][12] == 0 && got[0][13] == 60);
	flen = 26; part(100, 1, 0); part(100, 1, 1); flen -= 10; run();
	assert(delivered == 1 && ifn.err == 1);		/* second one is cut */
	flen = 26; part(100, 1, 1); f[26 + 11] ^= 1; run();
	assert(delivered == 0 && ifn.err == 1);		/* false source */
	flen = 26; part(100, 1, 1); memcpy(f + 26, "\xaa\xaa\3\0\0\0", 6); run();
	assert(delivered == 0 && ifn.err == 1);		/* normal frame, bit set */
	flen = 26; part(2300, 1, 1); run();
	assert(delivered == 0 && ifn.err == 1);		/* too long for a cluster */
	srandom(1);
	for (int n = 0; n < 300000; n++) {
		flen = 26;
		if (n & 1) { part(random() % 300, random() & 1, 0);
			part(random() % 300, 1, random() & 1); }
		else flen += random() % 200;
		for (int k = random() % 6; k > 0 || (!(n & 1) && k > -40); k--)
			if (flen > 26) f[26 + random() % (flen - 26)] = random();
		if (random() & 1) flen = 26 + random() % (flen - 25);
		run();
	}
	/* brcmsmac: 1000 * data bits per symbol = kb/s * 4 */
	static const int kbps[8] =
	    { 6500, 13000, 19500, 26000, 39000, 52000, 58500, 65000 };
	for (int mcs = 0; mcs < 8; mcs++)
		for (int len = 14; len < 4000; len++) {
			int k = kbps[mcs] * 4;
			int ns = ((16 + 8 * len + 6) * 1000 + k - 1) / k + 1 + 3;
			uint8_t p[6];
			assert(bnw_lsig_len(len, mcs) == 3 * ns - 3);
			assert(3 * ns - 3 < 4096 || mcs == 0);
			bnw_plcp_ht(p, len, mcs);
			assert(p[0] == mcs && (p[1] | p[2] << 8) == len &&
			    p[3] == 7 && !p[4] && !p[5]);
		}
	puts("all tests passed");
	return 0;
}
'''
with tempfile.TemporaryDirectory() as d:
    c = os.path.join(d, 't.c')
    open(c, 'w').write(C)
    exe = os.path.join(d, 't')
    subprocess.run(['cc', '-g', '-O1', '-Wall', '-Wno-unused-function',
                    '-fsanitize=address,undefined',
                    '-fno-sanitize-recover=undefined', '-o', exe, c], check=True)
    sys.exit(subprocess.run([exe]).returncode)

#!/usr/bin/env python3
"""Test the 802.11n parts of the NetBSD port on this computer.

  python3 tools/test_ht.py /path/to/netbsd/src

Takes ieee80211_input_amsdu() and the MCS table, PLCP and L-SIG functions out
of the kernel sources and runs them under ASan/UBSan with a small replacement
for mbufs: correct A-MSDUs, wrong ones, and random data.  Then the whole
reordering buffer (ieee80211_ht.c) against a simulated sender that loses,
repeats and shuffles frames.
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
	puts("A-MSDU and headers: all tests passed");
	return 0;
}
'''

ht = open(os.path.join(SRC, 'sys/net80211/ieee80211_ht.c')).read()
ht = re.sub(r'^(#include|__KERNEL_RCSID).*$', '', ht, flags=re.M)
hdr = open(os.path.join(SRC, 'sys/net80211/ieee80211.h')).read()


def header(name):
    # a struct or a #define, exactly as in the kernel
    m = re.search(r'^struct ' + name + r' \{.*?^\} __packed;\n', hdr, re.S | re.M)
    if m is None:
        m = re.search(r'^#define\s+' + name + r'\b.*\n', hdr, re.M)
    assert m, name
    return m.group(0)


BA = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t u_int8_t; typedef uint16_t u_int16_t; typedef uint32_t u_int32_t;
#define __packed __attribute__((__packed__))
#define MAX(a, b) ((a) > (b) ? (a) : (b))
#define IEEE80211_ADDR_LEN 6
#define IEEE80211_NODE_HT 0x40
#define IEEE80211_M_STA 1
#define IEEE80211_M_HOSTAP 6
#define IEEE80211_BA_NTID 8
#define IEEE80211_BA_MAXWIN 64
#define IEEE80211_STATUS_SUCCESS 0
#define IEEE80211_STATUS_DECLINED 37
#define IEEE80211_ADDR_EQ(a, b) (memcmp(a, b, 6) == 0)
''' + ''.join(map(header, '''ieee80211_frame ieee80211_qosframe
ieee80211_frame_bar ieee80211_action_addba_req ieee80211_action_delba
ieee80211_action_addba_resp IEEE80211_ACTION_ADDBA_RESP
IEEE80211_FC0_VERSION_MASK IEEE80211_FC0_VERSION_0 IEEE80211_FC0_TYPE_MASK
IEEE80211_FC0_TYPE_DATA IEEE80211_FC0_SUBTYPE_QOS IEEE80211_FC0_SUBTYPE_NODATA
IEEE80211_FC1_DIR_MASK IEEE80211_FC1_DIR_DSTODS IEEE80211_FC1_MORE_FRAG
IEEE80211_SEQ_FRAG_MASK IEEE80211_SEQ_SEQ_SHIFT IEEE80211_BAR_MULTITID
IEEE80211_BA_PARAM_TID IEEE80211_BA_PARAM_TID_S IEEE80211_BA_PARAM_SIZE_S
IEEE80211_BA_PARAM_IMMEDIATE IEEE80211_ACTION_CAT_BA IEEE80211_ACTION_ADDBA_REQ
IEEE80211_ACTION_DELBA IEEE80211_DELBA_TID_S IEEE80211_DELBA_INITIATOR
'''.split())) + r'''
#define IEEE80211_QOS_TID 0x0f
#define IEEE80211_IS_DSTODS(wh) (((wh)->i_fc[1] & 3) == 3)
struct mbuf { uint8_t *m_data; int m_len, id; };
struct ieee80211_rx_ba;
struct callout { int on; };
struct ieee80211com;
struct ieee80211_node { uint8_t ni_macaddr[6]; int ni_flags, ni_associd;
    struct ieee80211com *ni_ic;
    struct ieee80211_rx_ba *ni_rxba[8]; };
struct ieee80211com { struct ieee80211_node *ic_bss; uint8_t ic_myaddr[6];
    int ic_opmode;
    int ic_ba_rxwin; struct callout ic_ba_ch; struct ieee80211_node *ic_sta;
    void (*ic_ba_tx_resp)(struct ieee80211_node *, int, int, int, int);
    void (*ic_ba_tx_stop)(struct ieee80211_node *, int);
    void (*ic_ba_tx_newkey)(struct ieee80211_node *);
    struct { unsigned bs_agreed, bs_declined, bs_inorder, bs_held, bs_gap,
    bs_beyond, bs_old, bs_dup, bs_restart, bs_bar; } ic_ba_stats; };
static int hz = 100, now = 0x7ffffff0, live, status, win, nout, out[1 << 20];
static int leave_at = -1;
static int getticks(void) { return now; }
static void m_freem(struct mbuf *m) { if (m) { free(m->m_data); free(m); live--; } }
#define mtod(m, t) ((t)(m)->m_data)
#define malloc(s, t, f) calloc(1, s)
#define free(p, t) free(p)
#define callout_pending(c) ((c)->on)
#define callout_schedule(c, t) ((c)->on = 1)
#define callout_init(c, f) ((void)0)
#define callout_setfunc(c, f, a) ((void)0)
#define callout_halt(c, l) ((void)0)
#define callout_destroy(c) ((void)0)
#define splnet() 0
#define splx(s) ((void)(s))
void ieee80211_ba_stop_all(struct ieee80211_node *);
#define ieee80211_ref_node(n) (n)
#define ieee80211_free_node(n) ((void)(n))
static void ieee80211_iterate_nodes(struct ieee80211_node **t,
    void (*f)(void *, struct ieee80211_node *), void *a) { f(a, *t); }
static void ieee80211_input_pwrsave(struct ieee80211com *ic,
    struct ieee80211_node *ni, uint8_t fc) { }
static int ieee80211_input_frame(struct ieee80211com *ic, struct mbuf *m,
    struct ieee80211_node *ni, int rssi, uint32_t ts, bool ba)
    { assert(ba && nout < 1 << 20 && rssi == (m->id & 0x7f)); out[nout++] = m->id;
      m_freem(m);
      if (nout == leave_at) { ieee80211_ba_stop_all(ni); }	/* node leaves */
      return 0; }
static int ieee80211_send_addba_resp(struct ieee80211com *ic,
    struct ieee80211_node *ni, int d, int st, int par, int to)
    { status = st; win = par >> 6; return 0; }
''' + ht + r'''
#undef malloc
#undef free
static struct ieee80211_node bss, sta;
static struct ieee80211com ic = { &bss, { 2, 1, 1, 1, 1, 1 },
    IEEE80211_M_HOSTAP, 16 };
static struct ieee80211_node *from = &sta;	/* what the node search gives */
static struct mbuf *mk(int len) { struct mbuf *m = calloc(1, sizeof *m);
    m->m_data = calloc(1, len); m->m_len = len; live++; return m; }
static void in(int id) { struct mbuf *m = mk(26);
    m->m_data[0] = 0x88; m->m_data[1] = 1; memcpy(m->m_data + 4, ic.ic_myaddr, 6);
    m->m_data[22] = id << 4; m->m_data[23] = id >> 4; m->id = id;
    memcpy(m->m_data + 10, from->ni_macaddr, 6);
    assert(ieee80211_ba_input(&ic, m, from, id & 0x7f, 0)); }
static void action(const void *p, int n) { struct mbuf *m = mk(24 + n);
    memcpy(m->m_data + 4, ic.ic_myaddr, 6); memcpy(m->m_data + 24, p, n);
    memcpy(m->m_data + 10, from->ni_macaddr, 6);
    ieee80211_ba_recv_action(&ic, m, from); m_freem(m); }
static void addba(int par, int ssn) { uint8_t b[9] =
    { 3, 0, 1, par, par >> 8, 0, 0, ssn << 4, ssn >> 4 }; action(b, 9); }
static void bar(int ssn) { struct mbuf *m = mk(20); m->m_data[0] = 0x84;
    memcpy(m->m_data + 4, ic.ic_myaddr, 6); m->m_data[18] = ssn << 4;
    m->m_data[19] = ssn >> 4;
    memcpy(m->m_data + 10, from->ni_macaddr, 6);
    ieee80211_ba_recv_bar(&ic, m, from); m_freem(m); }
static void tick(int n) { now = (int)((unsigned)now + n);
    if (ic.ic_ba_ch.on) { ic.ic_ba_ch.on = 0; ba_age(&ic); } }

static int txr[4], txstop = -9, txkey;
static void tx_resp(struct ieee80211_node *n, int t, int d, int s, int w)
    { txr[0] = t; txr[1] = d; txr[2] = s; txr[3] = w; }
static void tx_stop(struct ieee80211_node *n, int t) { txstop = t; }
static void tx_newkey(struct ieee80211_node *n) { txkey++; }

/* loss per thousand; up: the sender gives up after so many tries */
static void simulate(int seed, int loss, int giveup, int total) {
	static int tries[1 << 20]; static char acked[1 << 20];
	int base = 0, start = random() & 0xfff, lost = 0;
	memset(tries, 0, sizeof tries); memset(acked, 0, sizeof acked);
	nout = 0; addba(2 | (random() % 3 ? 16 : 64) << 6, start);
	assert(status == 0 && win == 16);
	while (base < total) {
		for (int i = base; i < base + win && i < total; i++) {
			if (acked[i]) continue;
			if (tries[i] == giveup) { acked[i] = 2; lost++; continue; }
			tries[i]++;
			if (random() % 1000 >= loss) { in(start + i);
				/* sometimes the Block Ack is lost: sent again */
				if (random() % 1000 >= loss / 2) acked[i] = 1; }
		}
		int old = base;
		while (base < total && acked[base]) base++;
		if (base != old && random() % 2 && lost) bar(start + base);
		if (random() % 8 == 0) tick(1);
	}
	/* one gap each time; the window has room for 8 */
	for (int i = 0; i < 8; i++) tick(20);
	/* nothing twice, always forward, and nothing more is missing */
	int prev = -1, n = 0; static char seen[1 << 20]; memset(seen, 0, sizeof seen);
	for (int i = 0; i < nout; i++) { int id = out[i] - start;
		assert(id > prev && !seen[id]); seen[id] = 1; prev = id; n++; }
	assert(n + lost >= total); if (!lost) assert(n == total);
	assert(live == 0);
}
int main(void) {
	sta.ni_flags = IEEE80211_NODE_HT; sta.ni_associd = 1; ic.ic_sta = &sta;
	sta.ni_ic = bss.ni_ic = &ic;
	for (int s = 0; s < 400; s++) { srandom(s);
		simulate(s, s % 5 * 100, s % 3 ? 1000 : 3, 20000); }
	assert(ic.ic_ba_stats.bs_restart == 0);
	/* a gap: held for 100 ms, then passed up */
	nout = 0; addba(2, 4094); assert(win == 16); in(4095); in(4096 + 1);
	assert(nout == 0); tick(5); assert(nout == 0); tick(6);
	assert(nout == 1); tick(11); assert(nout == 2 && live == 0);
	in(4094); assert(nout == 2 && live == 0);	/* too late */
	/* the station numbers anew */
	for (int i = 0; i < 200; i++) in(3000 + i);
	assert(nout == 2 + 200 - 127 &&	/* 4094 was the first */
	    ic.ic_ba_stats.bs_restart == 1);
	/* refused: delayed, TID 9, switched off */
	addba(0, 0); assert(status == 37); addba(2 | 9 << 2, 0);
	assert(status == 37); ic.ic_ba_rxwin = 0; addba(2, 0);
	assert(status == 37); ic.ic_ba_rxwin = 16;
	/* DELBA passes up what waits; then there is no agreement */
	nout = 0; addba(2, 10); in(12); in(11);
	action("\3\2\0\10\0\0", 6); assert(nout == 2 && out[0] == 11 && !live);
	assert(sta.ni_rxba[0] == NULL);
	/* one past the window of 16 moves it by exactly one */
	nout = 0; addba(2, 10); in(12); in(25); assert(nout == 0);
	in(26); assert(nout == 0); in(11); assert(nout == 2 && out[0] == 11);
	bar(25); assert(nout == 4 && out[3] == 26 && live == 0);
	/* a new key drops what waits but keeps the agreement */
	nout = 0; addba(2, 10); in(12); ieee80211_ba_newkey(&sta);
	assert(live == 0 && sta.ni_rxba[0]); in(10); in(11); in(12); assert(nout == 3);
	/* the station leaves while its frames are passed up */
	nout = 0; addba(2, 10); for (int i = 11; i < 20; i++) in(i);
	leave_at = 3; in(10); assert(nout == 3 && live == 0 && !sta.ni_rxba[0]);
	leave_at = -1;
	/* what the driver hears about its own agreements */
	ic.ic_ba_tx_resp = tx_resp; ic.ic_ba_tx_stop = tx_stop;
	ic.ic_ba_tx_newkey = tx_newkey;
	action("\3\1\7\0\0\2\20\0\0", 9);	/* agreed: 64 frames */
	assert(txr[0] == 0 && txr[1] == 7 && txr[2] == 0 && txr[3] == 64);
	action("\3\1\10\45\0\26\4\0\0", 9);	/* refused, TID 5, 16 */
	assert(txr[0] == 5 && txr[1] == 8 && txr[2] == 1 && txr[3] == 16);
	action("\3\1\11\0\0\0\20\0\0", 9);	/* delayed: as refused */
	assert(txr[1] == 9 && txr[2] == 1);
	action("\3\1\12\0\0\2\20\0", 8); assert(txr[1] == 9);	/* cut */
	action("\3\2\0\10\0\0", 6); assert(txstop == -9);	/* its own */
	action("\3\2\0\0\0\0", 6); assert(txstop == 0);	/* ours */
	ieee80211_ba_newkey(&sta); assert(txkey == 1);
	ieee80211_ba_stop_all(&sta); assert(txstop == -1);
	/* anything at all */
	for (int i = 0; i < 2000000; i++) {
		if (nout > 1 << 19) nout = 0;
		int r = random() % 1000;
		if (r < 3) addba(random() & 0xffff, random() & 0xfff);
		else if (r < 5) { uint8_t b[12]; for (int k = 0; k < 12; k++)
			{ b[k] = random(); } b[0] = 3; b[1] &= 3; action(b, random() % 13); }
		else if (r < 15) bar(random() & 0xfff);
		else if (r < 30) tick(random() % 12);
		else if (r < 31) ieee80211_ba_stop_all(&sta);
		else { int len = random() % 40 + 1; struct mbuf *m = mk(len);
			for (int k = 0; k < len; k++) m->m_data[k] = random();
			if (len >= 26 && random() % 8) { m->m_data[0] = 0x88;
				m->m_data[1] = 1; m->m_data[22] &= 0xf0;
				memcpy(m->m_data + 4, ic.ic_myaddr, 6);
				if (random() % 4) m->m_data[23] = i >> 9; }
			if (!ieee80211_ba_input(&ic, m, &sta, 0, 0)) m_freem(m); }
	}
	ieee80211_ba_stop_all(&sta); assert(live == 0);

	/* we are the station: the access point is ic_bss itself */
	ic.ic_opmode = IEEE80211_M_STA; from = &bss; bss.ni_ic = &ic;
	bss.ni_flags = IEEE80211_NODE_HT; bss.ni_associd = 1;
	memcpy(bss.ni_macaddr, "\2\7\7\7\7\7", 6);
	nout = 0; status = -1; addba(16 << 6 | 2, 100); assert(status == 0);
	in(100); in(102); in(103); assert(nout == 1);
	in(101); assert(nout == 4 && out[1] == 101 && out[3] == 103);
	in(105); assert(nout == 4); tick(50); assert(nout == 5 && out[4] == 105);
	in(108); bar(108); assert(nout == 6 && out[5] == 108);
	{	/* a stranger's frame also comes with ic_bss as its node */
		struct mbuf *m = mk(26); m->m_data[0] = 0x88; m->m_data[1] = 2;
		memcpy(m->m_data + 4, ic.ic_myaddr, 6);
		memcpy(m->m_data + 10, "\2\7\7\7\7\x8", 6);
		m->m_data[22] = 109 << 4 & 0xff; m->m_data[23] = 109 >> 4;
		assert(!ieee80211_ba_input(&ic, m, &bss, 0, 0)); m_freem(m); }
	bss.ni_flags = 0; status = -1; addba(16 << 6 | 2, 5);
	assert(status == -1);			/* not agreed on 802.11n */
	ieee80211_ba_stop_all(&bss); assert(live == 0);
	puts("reordering: all tests passed");
	return 0;
}
'''


def run(name, text):
    c = os.path.join(d, name + '.c')
    open(c, 'w').write(text)
    exe = os.path.join(d, name)
    subprocess.run(['cc', '-g', '-O1', '-Wall', '-Wno-unused-function',
                    '-fsanitize=address,undefined',
                    '-fno-sanitize-recover=undefined', '-o', exe, c], check=True)
    return subprocess.run([exe]).returncode


with tempfile.TemporaryDirectory() as d:
    sys.exit(run('amsdu', C) or run('ba', BA))

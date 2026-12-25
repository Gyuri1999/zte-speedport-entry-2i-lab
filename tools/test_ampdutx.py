#!/usr/bin/env python3
"""Test the A-MPDU transmit code of if_bnw.c on this computer.

usage: test_ampdutx.py NETBSD-SRC

The code is taken from the driver as it is.  Around it: a chip that reads the
transmit ring and the headers and answers with statuses as the microcode does,
and a station that loses frames and Block Acks and puts frames in order.
"""
import os
import re
import subprocess
import sys
import tempfile

if len(sys.argv) != 2:
    sys.exit(__doc__)
SRC = sys.argv[1]
drv = open(os.path.join(SRC, 'sys/arch/evbmips/bcm63381/if_bnw.c')).read()


def cut(pat):
    m = re.search(pat, drv, re.S | re.M)
    assert m, pat
    return m.group(0) + '\n'


def func(name):
    return cut(r'^static [a-z0-9_ ]+\n' + name + r'\(.*?^\}$')


defs = ''.join(m + '\n' for m in re.findall(
    r'^#define\s+(?:BNW_(?:BA_TX|AGG_|TXH_|TX_COOKIE|MC_COOKIE|NSLOTS|RINGSIZE'
    r'|BUFSIZE|BUF\b|NMCS|NKEYS|NGROUPKEYS|ALGO_AES|PLCP_LEN|BA_(?:FREE|WAIT|'
    r'SENT|DONE))|\s?DMA64_|D11_(?:XMITSTAT|DMA_TX)).*$', drv, re.M))

C = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/queue.h>
#undef TAILQ_FOREACH
#define TAILQ_FOREACH(v, h, f) for ((v) = (h)->tqh_first; (v); (v) = (v)->f.tqe_next)
#define __packed __attribute__((__packed__))
#define MAX(a, b) ((a) > (b) ? (a) : (b))
#define MIN(a, b) ((a) < (b) ? (a) : (b))
#undef howmany
#define howmany(x, y) (((x) + ((y) - 1)) / (y))
#undef roundup
#define roundup(x, y) (howmany(x, y) * (y))
#define htole32(x) (x)
#define DELAY(n) ((void)0)
#define splnet() 0
#define splx(s) ((void)(s))
typedef unsigned u_int; typedef uint32_t bus_addr_t;
''' + defs + r'''
#define IEEE80211_AMPDU_PARAM_MAXLEN 3
#define IEEE80211_AMPDU_PARAM_SPACING 0x1c
#define IEEE80211_NODE_QOS 2
#define IEEE80211_NODE_PWR_MGT 0x10
#define IEEE80211_NODE_HT 0x40
#define IEEE80211_M_HOSTAP 6
#define IEEE80211_F_PRIVACY 0x10
#define IEEE80211_KEY_SWCRYPT 1
#define IEEE80211_CIPHER_AES_CCM 3
#define IEEE80211_DELBA_REASON_END 38
#define IEEE80211_FC0_VERSION_0 0
#define IEEE80211_FC0_TYPE_CTL 4
#define IEEE80211_FC0_SUBTYPE_BAR 0x80
#define IEEE80211_FC1_DIR_NODS 0
#define IEEE80211_FC1_WEP 0x40
#define IEEE80211_FC1_RETRY 8
#define IEEE80211_SEQ_SEQ_SHIFT 4
#define IEEE80211_CRC_LEN 4
#define IEEE80211_WEP_MICLEN 8
#define IEEE80211_ADDR_COPY(a, b) memcpy(a, b, 6)
#define IFF_OACTIVE 1
#define BPF_D_OUT 0
#define bpf_mtap(a, b, c) ((void)0)
#define bpf_mtap3(a, b, c) ((void)0)
#define if_statinc(i, f) ((i)->f++)
struct ieee80211_frame { uint8_t i_fc[2], i_dur[2], i_addr1[6], i_addr2[6],
    i_addr3[6], i_seq[2]; };
struct ieee80211_frame_bar { uint8_t i_fc[2], i_dur[2], i_ra[6], i_ta[6],
    i_ctl[2], i_seq[2]; };
struct mbuf { struct mbuf *m_nextpkt; int m_len, id; struct { int len; } m_pkthdr;
    uint8_t *m_data; };
struct ifqueue { struct mbuf *ifq_head, *ifq_tail; int ifq_len, ifq_maxlen; };
#define IF_ENQUEUE(q, m) do { (m)->m_nextpkt = 0; if (!(q)->ifq_tail) \
    (q)->ifq_head = m; else (q)->ifq_tail->m_nextpkt = m; (q)->ifq_tail = m; \
    (q)->ifq_len++; } while (0)
#define IF_DEQUEUE(q, m) do { (m) = (q)->ifq_head; if (m) { \
    if (!((q)->ifq_head = (m)->m_nextpkt)) (q)->ifq_tail = 0; \
    (m)->m_nextpkt = 0; (q)->ifq_len--; } } while (0)
struct ifnet { int if_oerrors, if_opackets, if_flags, if_timer; void *if_softc;
    struct ifqueue if_snd; };
struct cipher { int ic_cipher; };
struct ieee80211_key { int wk_flags, wk_keyix; const struct cipher *wk_cipher; };
struct ieee80211_node;
struct ieee80211com { int ic_flags, ic_opmode; struct ifnet *ic_ifp;
    uint8_t ic_myaddr[6]; void *ic_rawbpf;
    void (*ic_set_tim)(struct ieee80211_node *, int); };
struct ieee80211_node { struct ieee80211com *ni_ic; int ni_flags, ni_associd, refs;
    uint16_t ni_txseqs[17]; uint8_t ni_ampdu_param, ni_macaddr[6];
    struct ieee80211_key ni_ucastkey; };
struct ieee80211_amrr_node { int amn_txcnt, amn_retrycnt; };
struct bnw_hwkey { int hk_algo; };
''' + cut(r'^struct bnw_txba \{.*?^\};$') + cut(r'^struct bnw_node \{.*?^\};$') + r'''
struct bnw_softc { struct ifnet sc_if, sc_apif; struct ieee80211com sc_ic, sc_apic; bool sc_apon;
    int sc_httest, sc_htmcs, sc_curchan, sc_txidx, sc_txused, sc_txmax,
    sc_tx_timer, sc_mcused; struct bnw_hwkey sc_hwkey[BNW_NKEYS];
    struct { bus_addr_t ds_addr; } sc_txseg; uint8_t *sc_txkva;
    bool sc_txbusy[BNW_NSLOTS], sc_txnoack[BNW_NSLOTS], sc_txrc[BNW_NSLOTS],
    sc_mcbusy[BNW_NSLOTS];
    int8_t sc_txmcs[BNW_NSLOTS]; struct ieee80211_node *sc_txni[BNW_NSLOTS];
    uint8_t sc_txagg[BNW_NSLOTS]; uint16_t sc_txseq[BNW_NSLOTS],
    sc_txgen[BNW_NSLOTS]; TAILQ_HEAD(, bnw_node) sc_balist; int sc_ampdutx;
    u_int sc_nmcstx[8], sc_nmcsok[8], sc_ntx, sc_ntxack;
    struct { u_int asked, agreed, refused, ampdus, frames, again, lost, noba,
    supr, bar, qdrop, nostat; } sc_bs; };
static int live;
static struct mbuf *mk(int len) { struct mbuf *m = calloc(1, sizeof *m);
    m->m_data = calloc(1, len); m->m_len = m->m_pkthdr.len = len; live++; return m; }
static void m_freem(struct mbuf *m) { free(m->m_data); free(m); live--; }
#define MGETHDR(m, a, b) ((m) = mk(100))
#define mtod(m, t) ((t)(m)->m_data)
static void m_copydata(const struct mbuf *m, int o, int l, void *p)
    { assert(o + l <= m->m_len); memcpy(p, m->m_data + o, l); }
static void le16enc(void *p, uint16_t v) { memcpy(p, &v, 2); }
static void le32enc(void *p, uint32_t v) { memcpy(p, &v, 4); }
static uint16_t rd16(const uint8_t *p) { return p[0] | p[1] << 8; }
static struct ieee80211_node *ieee80211_ref_node(struct ieee80211_node *n)
    { n->refs++; return n; }
static void ieee80211_free_node(struct ieee80211_node *n)
    { assert(n->refs > 1); n->refs--; }
static int ieee80211_hdrspace(struct ieee80211com *ic, const void *w) { return 26; }
static int encap_fail, wep;
/* the payload is replaced by a header and the frame's own number */
static struct mbuf *ieee80211_encap(struct ieee80211com *ic, struct mbuf *m,
    struct ieee80211_node *ni) {
	struct mbuf *n;
	if (random() % 1000 < encap_fail) { if (random() & 1) ni->ni_txseqs[0]++;
		m_freem(m); return NULL; }
	n = mk(m->m_len + 34); n->id = m->id; n->m_data[0] = 0x88;
	n->m_data[1] = 2 | (wep ? 0x40 : 0); memcpy(n->m_data + 4, ni->ni_macaddr, 6);
	le16enc(n->m_data + 22, ni->ni_txseqs[0]++ << 4);
	memcpy(n->m_data + 34, &m->id, 4); m_freem(m); return n; }
static struct ieee80211_key *ieee80211_crypto_encap(struct ieee80211com *ic,
    struct ieee80211_node *ni, struct mbuf *m)
    { memset(m->m_data + 26, 0x5a, 8);
      return random() % 1000 < encap_fail ? NULL : &ni->ni_ucastkey; }
static int delba, addba, dialog, saved;
static int ieee80211_send_delba(struct ieee80211com *ic,
    struct ieee80211_node *ni, int t, int r) { delba++; return 0; }
static int ieee80211_send_addba_req(struct ieee80211com *ic,
    struct ieee80211_node *ni, int d, int t, int w, int s)
    { addba++; dialog = d; return 0; }
static void ieee80211_pwrsave(struct ieee80211com *ic,
    struct ieee80211_node *ni, struct mbuf *m) { saved++; m_freem(m); }
static uint32_t bnw_reg_read4(struct bnw_softc *, int);
static void bnw_reg_write4(struct bnw_softc *, int, uint32_t);
static int bnw_txant_phyctl(const struct bnw_softc *sc) { return 0xc0; }
static int bnw_txant_ctl1(const struct bnw_softc *sc) { return 0; }
static void bnw_start(struct ifnet *);
static void bnw_ba_run(struct bnw_softc *);
static void bnw_ba_txdone(struct bnw_softc *, int, bool, int, uint64_t);
static void bnw_tx(struct bnw_softc *, struct mbuf *, struct ieee80211_node *,
    struct ieee80211_key *);
''' + cut(r'^static const struct bnw_mcs \{.*?^\};$') + func('bnw_plcp_ht') \
    + func('bnw_lsig_len') + func('bnw_ht_next') + func('bnw_tx_desc') \
    + 'static void bnw_start_both(struct bnw_softc *s) { bnw_start(&s->sc_if); }\n' \
    + func('bnw_txeof') \
    + cut(r'^/\*\n \* A-MPDU transmission \(hw.*?^/\* end of A-MPDU transmission \*/$') \
    + r'''
#define TOTAL 200000
static struct bnw_softc sc;
static struct bnw_node bn;
static struct cipher ccm = { IEEE80211_CIPHER_AES_CCM };
static int rd, wr, loss, baloss, underflow;
static uint32_t st[64][2]; static int nst;
/* station: window of 64 */
static int rwin, order[TOTAL + 1], norder, got[4096], tim, nbar;
static bool have[4096];

static void up(void) { while (have[rwin]) { have[rwin] = false;
	assert(norder < TOTAL); order[norder++] = got[rwin]; rwin = (rwin + 1) & 0xfff; } }
static void moveto(int s) { while (rwin != s) { if (have[rwin])
	{ have[rwin] = false; order[norder++] = got[rwin]; } rwin = (rwin + 1) & 0xfff; } up(); }
static void hear(int seq, int id) { int d = (seq - rwin) & 0xfff;
	if (d >= 2048) return;		/* an old one */
	if (d >= 64) moveto((seq - 63) & 0xfff);
	have[seq] = true; got[seq] = id; up(); }

static uint32_t bnw_reg_read4(struct bnw_softc *s, int r) {
	if (r == D11_XMITSTAT0) return nst ? st[0][0] : 0;
	assert(r == D11_XMITSTAT1 && nst); uint32_t v = st[0][1];
	memmove(st, st + 1, sizeof st - sizeof st[0]); nst--; return v; }
static void bnw_reg_write4(struct bnw_softc *s, int r, uint32_t v)
	{ assert(r == D11_DMA_TX + DMA64_TXINDEX); wr = v / 16; }
static void bnw_start(struct ifnet *i) { bnw_ba_run(&sc); }
static void bnw_tx(struct bnw_softc *s, struct mbuf *m,
    struct ieee80211_node *ni, struct ieee80211_key *k) {
	const uint8_t *b = m->m_data;		/* only the BAR comes here */
	assert(m->m_len == 20 && b[0] == 0x84 && rd16(b + 16) == 4); nbar++;
	if (random() % 1000 >= loss) { int s1 = rd16(b + 18) >> 4;
		if (((s1 - rwin) & 0xfff) < 2048) moveto(s1); }
	m_freem(m); ieee80211_free_node(ni); }

/* The microcode: one A-MPDU from the ring, checked, sent and reported. */
static bool chip(void) {
	int first = rd, slot = rd, sum = 0, total = 0, n = 0, hi = -1, pad = 0, mcs = 0;
	int heard[64], nh = 0;
	if (rd == wr) return false;
	for (;; slot = (slot + 1) % BNW_NSLOTS) {
		assert(n < 64 && slot != wr);	/* all of it must be there */
		const uint32_t *d = (uint32_t *)sc.sc_txkva + slot * 4;
		const uint8_t *h = BNW_BUF(sc.sc_txkva, slot), *f = h + BNW_TXH_LEN;
		int mark = rd16(h) >> 9 & 3, len = d[1] - BNW_TXH_LEN;
		int plen = len + 4 + (f[1] & 0x40 ? 8 : 0), seq = rd16(f + 22) >> 4;
		assert(d[0] >> 29 == 7 && !!(d[0] & DMA64_CTL0_TABLEEND) == (slot == 63));
		assert(sc.sc_txbusy[slot] && rd16(h + 76) == (BNW_TX_COOKIE | slot));
		assert(rd16(h + 55) == plen && h[54] == h[112] && h[20] == 2);
		assert((h[2] >> 4 | h[3] << 4) == (wep ? 7 : 0) && (h[2] & 7) == (wep ? 3 : 0));
		assert(!wep || !memcmp(h + 22, "ZZZZZZZZ", 8));
		assert(h[5] == f[1] && (h[0] & 1) && !!(h[0] & 8) == (n == 0));
		if (n == 0) { total = rd16(h + 113); mcs = h[112]; assert(h[115] == 0xf);
			assert(mark != 2 && rd16(h + 62) == bnw_lsig_len(total, mcs));
		} else assert(mark >= 2 && h[112] == mcs && h[115] == 7);
		sum += pad + 4 + plen;
		pad = (4 - plen % 4) % 4 + h[51] * 4;
		assert((plen + 4 + pad) * 32 >= 8 * bnw_mcs[mcs].ndbps || mark == 3);
		assert(((seq - bn.bn_ba.ba_start) & 0xfff) < 64);
		if (hi >= 0) assert(((seq - hi) & 0xfff) < 64 && seq != hi);
		hi = seq; n++;
		if (random() % 1000 >= loss) { int id; memcpy(&id, f + 34, 4);
			heard[nh++] = seq | id << 12; }
		if (mark == 3) { assert(h[51] == 0); break; }
	}
	assert(n <= sc.sc_ampdutx && sum == total);
	assert(n == 1 || (total <= bnw_ba_maxlen(mcs, bn.bn_ni.ni_ampdu_param) &&
	    16 * howmany(22 + 8 * total, bnw_mcs[mcs].ndbps) / 4 <= 16100));
	rd = (slot + 1) % BNW_NSLOTS;
	uint32_t s0 = (uint32_t)(BNW_TX_COOKIE | first) << 16 | 0x61;
	if (random() % 1000 < underflow) {	/* nothing on the air */
		st[nst][0] = s0 | 3 << 2; st[nst++][1] = 0; return true; }
	for (int i = 0; i < nh; i++) hear(heard[i] & 0xfff, heard[i] >> 12);
	if (nh == 0 || random() % 1000 < baloss) {
		st[nst][0] = s0; st[nst++][1] = 0; return true; }
	uint64_t map = 0; int ssn = (hi - 63) & 0xfff;
	/* a bitmap that starts at the window or ends at the last frame */
	if (random() & 1 && ((hi - bn.bn_ba.ba_start) & 0xfff) < 64)
		ssn = bn.bn_ba.ba_start;
	for (int i = 0; i < nh; i++)
		map |= 1ULL << ((heard[i] - ssn) & 0xfff);
	st[nst][0] = s0 | 2 | (map & 0xf) << 12; st[nst++][1] = ssn << 4;
	st[nst][0] = 0x21 | (map >> 4 & 0xf) << 1 | (map & 0xffffff00);
	st[nst++][1] = map >> 32;
	return true; }
static void settim(struct ieee80211_node *ni, int s) { tim = s; }

static void simulate(int seed) {
	struct bnw_txba *ba = &bn.bn_ba; int next = 0, idle = 0;
	srandom(seed);
	loss = (int[]){ 0, 20, 100, 400 }[seed % 4]; baloss = loss / 2;
	underflow = seed % 3 ? 0 : 50; encap_fail = seed % 5 ? 0 : 5;
	wep = seed & 1; memset(ba, 0, sizeof *ba); memset(have, 0, sizeof have);
	memset(&sc.sc_bs, 0, sizeof sc.sc_bs);
	sc.sc_ampdutx = 1 + random() % 32; sc.sc_htmcs = seed % 9 - 1;
	bn.bn_maxmcs = 7; bn.bn_mcs = 5;
	bn.bn_ni.ni_ampdu_param = random() & 0x1f;
	bn.bn_ni.ni_flags = IEEE80211_NODE_HT | IEEE80211_NODE_QOS;
	sc.sc_ic.ic_flags = wep ? IEEE80211_F_PRIVACY : 0;
	bn.bn_ni.ni_txseqs[0] = random(); norder = nbar = 0;
	addba = 0; ba->ba_want = true; bnw_ba_tick(&sc, &bn); assert(addba == 1);
	bnw_ba_resp(&bn.bn_ni, 0, dialog, 0, seed % 7 ? 64 : 0);
	assert(ba->ba_state == BNW_BA_ON); rwin = ba->ba_start;
	while (idle < 50) {
		for (int k = random() % 40; k > 0 && next < 5000; k--) {
			if (IF_QFULL(&ba->ba_txq)) break;
			struct mbuf *m = mk(random() % 3 ? 1500 : 20 + random() % 200);
			m->id = next++; IF_ENQUEUE(&ba->ba_txq, m); }
		bnw_ba_run(&sc);
		for (int k = random() % 3; k > 0; k--) { if (!chip()) break; }
		bnw_txeof(&sc);
		if (random() % 50 == 0) {	/* sleeps for a while */
			struct ifqueue q = ba->ba_txq; memset(&ba->ba_txq, 0, sizeof q);
			ba->ba_txq.ifq_maxlen = q.ifq_maxlen; tim = 0;
			bn.bn_ni.ni_flags |= IEEE80211_NODE_PWR_MGT;
			while (chip()) bnw_txeof(&sc);
			bnw_ba_run(&sc); assert(rd == wr);
			assert(tim || ba->ba_start == ba->ba_next);
			bn.bn_ni.ni_flags &= ~IEEE80211_NODE_PWR_MGT; ba->ba_txq = q; }
		if (next == 5000 && !ba->ba_txq.ifq_len && ba->ba_start == ba->ba_next)
			idle++;
	}
	assert(rd == wr && nst == 0 && sc.sc_txused == 0 && ba->ba_inflight == 0);
	assert(live == 0 && bn.bn_ni.refs == 1);
	moveto(ba->ba_start);
	for (int i = 1; i < norder; i++) assert(order[i] > order[i - 1]);
	if (!encap_fail) assert(norder + (int)sc.sc_bs.lost >= next && norder <= next);
	if (loss == 0 && !underflow && !encap_fail)
		assert(norder == next && !sc.sc_bs.again && !nbar);
	/* end it with frames everywhere: old statuses must do nothing */
	for (int k = 0; k < 100; k++) { struct mbuf *m = mk(1000); m->id = k;
		IF_ENQUEUE(&ba->ba_txq, m); }
	bnw_ba_run(&sc); assert(ba->ba_inflight > 0);
	while (chip()) continue;
	if (seed & 1) { bnw_ba_stop(&bn.bn_ni, -1); assert(live == 0);
	} else { delba = 0; bnw_ba_newkey(&bn.bn_ni); assert(delba == 1);
		struct mbuf *m; assert(live == sc.sc_if.if_snd.ifq_len);
		for (;;) { IF_DEQUEUE(&sc.sc_if.if_snd, m); if (!m) break; m_freem(m); } }
	assert(TAILQ_EMPTY(&sc.sc_balist));
	bool again = seed & 2;		/* with a new agreement, or without */
	if (again) { ba->ba_state = BNW_BA_ASKED;
		bnw_ba_resp(&bn.bn_ni, 0, ba->ba_dialog, 0, 64); }
	bnw_txeof(&sc); assert(ba->ba_inflight == 0);
	if (again) bnw_ba_stop(&bn.bn_ni, -1);
	assert(sc.sc_txused == 0 && live == 0 && bn.bn_ni.refs == 1);
}
int main(void) {
	TAILQ_INIT(&sc.sc_balist); sc.sc_txkva = calloc(1, BNW_RINGSIZE + 64 * BNW_BUFSIZE);
	sc.sc_ic.ic_ifp = &sc.sc_if; sc.sc_if.if_softc = &sc; sc.sc_ic.ic_opmode = 6;
	sc.sc_ic.ic_set_tim = settim; sc.sc_hwkey[7].hk_algo = 3; sc.sc_curchan = 6;
	bn.bn_ni.ni_ic = &sc.sc_ic; bn.bn_ni.ni_associd = 1; bn.bn_ni.refs = 1;
	bn.bn_ni.ni_ucastkey = (struct ieee80211_key){ 0, 7, &ccm };
	for (int s = 0; s < 1000; s++) simulate(s);
	/* refused four times: not asked again; a wrong answer is ignored */
	struct bnw_txba *ba = &bn.bn_ba; memset(ba, 0, sizeof *ba); addba = 0;
	bn.bn_ni.ni_flags = IEEE80211_NODE_HT | IEEE80211_NODE_QOS;
	for (int i = 0; i < 40; i++) { ba->ba_want = true; bnw_ba_tick(&sc, &bn);
		bnw_ba_resp(&bn.bn_ni, 0, dialog + 1, 0, 64);
		assert(ba->ba_state != BNW_BA_ON);
		if (i & 1) bnw_ba_resp(&bn.bn_ni, 0, dialog, 37, 64); }
	assert(addba == 4);
	puts("A-MPDU transmission: all tests passed");
	return 0;
}
'''

C = C.replace('#define IF_DEQUEUE(q, m)', '#define IF_QFULL(q) '
              '((q)->ifq_len >= (q)->ifq_maxlen)\n#define IF_DEQUEUE(q, m)', 1)
with tempfile.TemporaryDirectory() as d:
    c = os.path.join(d, 't.c')
    open(c, 'w').write(C)
    subprocess.run(['cc', '-g', '-O1', '-Wall', '-Wno-unused-function',
                    '-Wno-macro-redefined', '-fsanitize=address,undefined',
                    '-fno-sanitize-recover=undefined', '-o', d + '/t', c],
                   check=True)
    sys.exit(subprocess.run([d + '/t']).returncode)

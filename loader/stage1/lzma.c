/*
 * Small LZMA decoder for spboot1: one call, whole input and whole output
 * in memory, the output is its own dictionary.  Written from the LZMA
 * specification.  Returns 0 when exactly outlen bytes were produced.
 */
#include "stage1.h"

#define	BITS		11
#define	MOVE		5
#define	TOP		(1u << 24)

#define	P_ISMATCH	0			/* [12 << 4] */
#define	P_ISREP		(P_ISMATCH + 192)	/* [12] */
#define	P_ISREPG0	(P_ISREP + 12)
#define	P_ISREPG1	(P_ISREPG0 + 12)
#define	P_ISREPG2	(P_ISREPG1 + 12)
#define	P_ISREP0LONG	(P_ISREPG2 + 12)	/* [12 << 4] */
#define	P_POSSLOT	(P_ISREP0LONG + 192)	/* [4][64] */
#define	P_ALIGN		(P_POSSLOT + 256)	/* [16] */
#define	P_POSDEC	(P_ALIGN + 16)		/* [115] */
#define	P_LEN		(P_POSDEC + 115)	/* length coder */
#define	P_REPLEN	(P_LEN + LEN_SIZE)
#define	P_LIT		(P_REPLEN + LEN_SIZE)

#define	LEN_CHOICE	0
#define	LEN_CHOICE2	1
#define	LEN_LOW		2			/* [16][8] */
#define	LEN_MID		(LEN_LOW + 128)		/* [16][8] */
#define	LEN_HIGH	(LEN_MID + 128)		/* [256] */
#define	LEN_SIZE	(LEN_HIGH + 256)

struct rc {
	const uint8_t *p, *end;
	uint32_t range, code;
	int over;
};

static void
rc_norm(struct rc *r)
{

	if (r->range < TOP) {
		r->range <<= 8;
		r->code <<= 8;
		if (r->p < r->end)
			r->code |= *r->p++;
		else
			r->over = 1;
	}
}

static unsigned
rc_bit(struct rc *r, uint16_t *prob)
{
	uint32_t v = *prob, bound = (r->range >> BITS) * v;
	unsigned bit;

	if (r->code < bound) {
		*prob = (uint16_t)(v + (((1u << BITS) - v) >> MOVE));
		r->range = bound;
		bit = 0;
	} else {
		*prob = (uint16_t)(v - (v >> MOVE));
		r->code -= bound;
		r->range -= bound;
		bit = 1;
	}
	rc_norm(r);
	return bit;
}

static uint32_t
rc_direct(struct rc *r, int n)
{
	uint32_t res = 0, t;

	do {
		r->range >>= 1;
		r->code -= r->range;
		t = 0 - (r->code >> 31);
		r->code += r->range & t;
		rc_norm(r);
		res = (res << 1) + t + 1;
	} while (--n);
	return res;
}

static unsigned
rc_tree(struct rc *r, uint16_t *probs, int nbits)
{
	unsigned m = 1;
	int i;

	for (i = 0; i < nbits; i++)
		m = (m << 1) + rc_bit(r, &probs[m]);
	return m - (1u << nbits);
}

static unsigned
rc_rtree(struct rc *r, uint16_t *probs, int nbits)
{
	unsigned m = 1, sym = 0, bit;
	int i;

	for (i = 0; i < nbits; i++) {
		bit = rc_bit(r, &probs[m]);
		m = (m << 1) + bit;
		sym |= bit << i;
	}
	return sym;
}

static unsigned
rc_len(struct rc *r, uint16_t *lp, unsigned posstate)
{

	if (rc_bit(r, &lp[LEN_CHOICE]) == 0)
		return rc_tree(r, &lp[LEN_LOW + (posstate << 3)], 3);
	if (rc_bit(r, &lp[LEN_CHOICE2]) == 0)
		return 8 + rc_tree(r, &lp[LEN_MID + (posstate << 3)], 3);
	return 16 + rc_tree(r, &lp[LEN_HIGH], 8);
}

int
lzma_decode(const uint8_t *in, size_t inlen, unsigned props,
    uint8_t *out, size_t outlen, uint16_t *probs, size_t nprobs)
{
	struct rc r;
	unsigned lc, lp, pb, state = 0, posstate, len, i;
	uint32_t rep0 = 0, rep1 = 0, rep2 = 0, rep3 = 0, dist;
	size_t pos = 0, n;

	if (props >= 9 * 5 * 5 || inlen < 5 || in[0] != 0)
		return -1;
	lc = props % 9;
	lp = (props / 9) % 5;
	pb = props / 45;
	n = P_LIT + ((size_t)0x300 << (lc + lp));
	if (n > nprobs)
		return -2;
	for (i = 0; i < n; i++)
		probs[i] = 1u << (BITS - 1);

	r.p = in + 5;
	r.end = in + inlen;
	r.range = 0xffffffffu;
	r.code = ((uint32_t)in[1] << 24) | ((uint32_t)in[2] << 16) |
	    ((uint32_t)in[3] << 8) | in[4];
	r.over = 0;

	while (pos < outlen) {
		if (r.over)
			return -3;
		posstate = pos & ((1u << pb) - 1);
		if (rc_bit(&r, &probs[P_ISMATCH + (state << 4) + posstate])
		    == 0) {
			unsigned prev = pos > 0 ? out[pos - 1] : 0;
			uint16_t *p = &probs[P_LIT + 0x300 *
			    (((pos & ((1u << lp) - 1)) << lc) +
			    (prev >> (8 - lc)))];
			unsigned sym = 1;

			if (state >= 7) {
				unsigned mb = out[pos - rep0 - 1], mbit, bit;

				do {
					mbit = (mb >> 7) & 1;
					mb <<= 1;
					bit = rc_bit(&r,
					    &p[((1 + mbit) << 8) + sym]);
					sym = (sym << 1) | bit;
					if (mbit != bit)
						break;
				} while (sym < 0x100);
			}
			while (sym < 0x100)
				sym = (sym << 1) | rc_bit(&r, &p[sym]);
			out[pos++] = (uint8_t)sym;
			state = state < 4 ? 0 : state < 10 ? state - 3 :
			    state - 6;
			continue;
		}
		if (rc_bit(&r, &probs[P_ISREP + state])) {
			if (pos == 0)
				return -4;
			if (rc_bit(&r, &probs[P_ISREPG0 + state]) == 0) {
				if (rc_bit(&r, &probs[P_ISREP0LONG +
				    (state << 4) + posstate]) == 0) {
					state = state < 7 ? 9 : 11;
					if (rep0 >= pos)
						return -5;
					out[pos] = out[pos - rep0 - 1];
					pos++;
					continue;
				}
			} else {
				if (rc_bit(&r, &probs[P_ISREPG1 + state])
				    == 0)
					dist = rep1;
				else {
					if (rc_bit(&r,
					    &probs[P_ISREPG2 + state]) == 0)
						dist = rep2;
					else {
						dist = rep3;
						rep3 = rep2;
					}
					rep2 = rep1;
				}
				rep1 = rep0;
				rep0 = dist;
			}
			len = rc_len(&r, &probs[P_REPLEN], posstate);
			state = state < 7 ? 8 : 11;
		} else {
			unsigned slot, nd;

			rep3 = rep2;
			rep2 = rep1;
			rep1 = rep0;
			len = rc_len(&r, &probs[P_LEN], posstate);
			state = state < 7 ? 7 : 10;
			slot = rc_tree(&r, &probs[P_POSSLOT +
			    ((len > 3 ? 3 : len) << 6)], 6);
			if (slot < 4)
				rep0 = slot;
			else {
				nd = (slot >> 1) - 1;
				rep0 = (2 | (slot & 1)) << nd;
				if (slot < 14)
					rep0 += rc_rtree(&r,
					    &probs[P_POSDEC + rep0 - slot],
					    (int)nd);
				else {
					rep0 += rc_direct(&r, (int)nd - 4)
					    << 4;
					rep0 += rc_rtree(&r,
					    &probs[P_ALIGN], 4);
				}
			}
			if (rep0 == 0xffffffffu)
				return -6;	/* end mark before outlen */
		}
		if (rep0 >= pos)
			return -5;
		len += 2;
		if (len > outlen - pos)
			return -7;
		for (i = 0; i < len; i++, pos++)
			out[pos] = out[pos - rep0 - 1];
	}
	return r.over ? -3 : 0;
}

/* Which system to start: see bootlog.h. */
#include "bootlog.h"

static uint32_t
get32(const uint8_t *p)
{

	return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 |
	    (uint32_t)p[2] << 8 | p[3];
}

static void
put32(uint8_t *p, uint32_t v)
{

	p[0] = (uint8_t)(v >> 24);
	p[1] = (uint8_t)(v >> 16);
	p[2] = (uint8_t)(v >> 8);
	p[3] = (uint8_t)v;
}

static int
blank(const uint8_t *p)
{
	int i;

	for (i = 0; i < BL_SIZE; i++)
		if (p[i] != 0xff)
			return 0;
	return 1;
}

static int
good(const uint8_t *p, uint32_t magic)
{

	return get32(p) == magic && bl_crc32(p, 60) == get32(p + 60);
}

static int
add(int page, uint32_t kind, uint32_t id)
{
	uint8_t b[BL_SIZE];
	int i;

	for (i = 0; i < BL_SIZE; i++)
		b[i] = 0;
	put32(b, BL_REC);
	put32(b + 4, kind);
	put32(b + 8, id);
	put32(b + 60, bl_crc32(b, 60));
	return bl_program(page, b);
}

/*
 * Whatever cannot be read or written leads to A, as without all this: a
 * fault in the log must not keep a good system from starting.
 */
enum bl_what
bl_choose(struct bl_b *b, int *tries)
{
	uint8_t p[BL_SIZE];
	uint32_t id, kind;
	int page, end = 0, ok = 0, fell = 0;

	*tries = 0;
	b->addr = b->len = b->crc = 0;
	if (bl_read(0, p) != 0 || !good(p, BL_INFO))
		return BL_START_A;
	/* the information is about what is in the slot now? */
	if (bl_head_crc(&id) != 0 || get32(p + 4) != id)
		return BL_START_A;
	b->addr = get32(p + 8);
	b->len = get32(p + 12);
	b->crc = get32(p + 16);
	if (b->addr < BL_B_FIRST || b->addr >= BL_B_END ||
	    b->addr % 131072 != 0 || b->len < 1024 ||
	    b->len > BL_B_END - b->addr)
		b->addr = b->len = 0;

	for (page = 1; page < BL_PAGES; page++) {
		if (bl_read(page, p) != 0)
			return BL_START_A;
		if (blank(p)) {
			end = page;
			break;
		}
		if (!good(p, BL_REC) || get32(p + 8) != id)
			continue;
		kind = get32(p + 4);
		if (kind == BL_TRY)
			(*tries)++;
		else if (kind == BL_OK)
			ok = 1;
		else if (kind == BL_FELL)
			fell = 1;
	}
	if (!fell) {
		if (ok)
			return BL_START_A;
		if (*tries < BL_TRIES) {
			if (end == 0 || add(end, BL_TRY, id) != 0)
				return BL_START_A;
			(*tries)++;
			return BL_START_A_WATCHED;
		}
		if (end != 0)
			(void)add(end, BL_FELL, id);
	}
	return b->len != 0 ? BL_START_B : BL_START_STOCK;
}

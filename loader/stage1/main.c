/*
 * spboot1: first stage for NetBSD on the Speedport Entry 2i (BCM63381).
 *
 * CFE can only start a kernel that unpacks to 0x80010000 and stays under
 * about 5.9 MB.  This small program is that "kernel": it moves itself out
 * of the way (start.S), checks and unpacks the real kernel that follows it
 * in the image, and jumps to it.
 *
 * Way back to the stock firmware: type the word "stock" on the serial
 * console during the wait.  spboot1 then erases one flash block (the
 * version head of the slot it was started from), so that CFE finds only
 * the stock version at the next power-on.
 *
 * With two systems in the slot (bootlog.h) the one before is started when
 * the new one does not come up in three tries; each of these is watched by
 * the hardware watchdog, so nobody has to switch the router off.
 *
 * ERASE_BLOCK is that block.  959 is the scratch block of the test window
 * (RAM test, nothing of value there).  425 is the slot 1 head.
 */
#include "stage1.h"
#include "bootlog.h"

#ifndef ERASE_BLOCK
#error ERASE_BLOCK
#endif
#if ERASE_BLOCK != 959 && ERASE_BLOCK != 425
#error ERASE_BLOCK must be 959 (test) or 425 (slot 1 head)
#endif

#define	REG(a)		(*(volatile uint32_t *)(a))
#define	UART_MCTL	0xb0000288u
#define	UART_FIFO	0xb0000294u
#define	WDT_CTL		0xb00000ecu
#define	WDT_COUNT	0xb00000e8u
#define	SOFTRST		0xb00000f4u
/*
 * 80 s at 50 MHz.  NetBSD knows by this very value that the watchdog is
 * ours: machdep.c leaves it running until the system has come up.
 */
#define	WDT_WATCH	4000000000u
#define	CHAINED		0x53504348u	/* "SPCH", first argument of main() */
#define	B_BUF		0x82000000u	/* the packed B; free at this time */
#define	B_LOAD		0x80010000u
#define	B_MAX		0x007f0000u
#define	COUNT_HZ	300000000u

#define	HS		0xb0001000u
#define	HS_GLOBAL	(HS + 0x000)
#define	HS_INT_STATUS	(HS + 0x008)
#define	HS_INT_MASK	(HS + 0x010)
#define	HS_PP0_COMMAND	(HS + 0x080)
#define	HS_PROF_CLK(n)	(HS + 0x100 + (n) * 0x20)
#define	HS_PROF_SIGNAL(n) (HS + 0x104 + (n) * 0x20)
#define	HS_PROF_MODE(n)	(HS + 0x108 + (n) * 0x20)
#define	HS_FIFO		((volatile uint8_t *)(HS + 0x200))
/* what the stock Linux leaves in profile 1 (read under NetBSD) */
#define	PROF1_CLK_VAL	0x00008020u
#define	PROF1_SIG_VAL	0x0000e004u
#define	GLOBAL_VAL	0x000f0000u

#define	ST_BUSY		0x01
#define	ST_WEL		0x02
#define	ST_EFAIL	0x04

struct payload {		/* big endian, written by mkimage.py */
	uint32_t magic;		/* "SPBP" */
	uint32_t load, entry;
	uint32_t rawlen, rawcrc;
	uint32_t complen, compcrc;
	uint32_t props;
};
#define	PAYLOAD_MAGIC	0x53504250u

extern uint8_t _start[], _payload[], __bss_start[], __bss_end[];
void	jump_to(uint32_t, uint32_t) __attribute__((noreturn));
uint32_t read_count(void);
void	main(uint32_t) __attribute__((noreturn));

static uint16_t probs[LZMA_NPROBS];
static uint32_t crctab[256];
static uint32_t prof = 1;	/* HS-SPI profile in use */

static void
putc(int c)
{

	if (c == '\n')
		putc('\r');
#ifdef QEMU_TEST	/* QEMU malta: 16550 at ISA 0x3f8 */
	while ((*(volatile uint8_t *)0xb80003fdu & 0x20) == 0)
		continue;
	*(volatile uint8_t *)0xb80003f8u = (uint8_t)c;
	return;
#endif
	while (((REG(UART_MCTL) >> 24) & 0x1f) >= 14)
		continue;
	REG(UART_FIFO) = (uint32_t)c;
}

static void
puts(const char *s)
{

	while (*s)
		putc(*s++);
}

static void
puthex(uint32_t v, int digits)
{

	while (digits-- > 0)
		putc("0123456789abcdef"[(v >> (digits * 4)) & 15]);
}

static int
getc(void)
{

#ifdef QEMU_TEST
	if ((*(volatile uint8_t *)0xb80003fdu & 1) == 0)
		return -1;
	return *(volatile uint8_t *)0xb80003f8u;
#endif
	if (((REG(UART_MCTL) >> 16) & 0x1f) == 0)
		return -1;
	return (int)(REG(UART_FIFO) & 0xff);
}

static void
udelay(uint32_t us)
{
	const uint32_t t0 = read_count();

	while (read_count() - t0 < us * (COUNT_HZ / 1000000))
		continue;
}

static void
stop(const char *why) __attribute__((noreturn));
static void
stop(const char *why)
{

	puts(why);
	puts("spboot1: stopped\n");
	for (;;)
		continue;
}

static uint32_t
crc32(const uint8_t *p, size_t n)
{
	uint32_t c = 0xffffffffu;

	while (n-- > 0)
		c = crctab[(c ^ *p++) & 0xff] ^ (c >> 8);
	return ~c;
}

/*
 * Flash: HS-SPI, chip select 0, profile 1, polled.  As bcmnand.c.
 */
static int
spi(const uint8_t *tx, size_t txlen, uint8_t *rx, size_t rxlen)
{
	uint32_t st = 0;
	uint16_t op;
	size_t i;
	int n;

	REG(HS_INT_STATUS) = 0xff001f1fu;
	if (rxlen > 0) {
		REG(HS_PROF_MODE(prof)) = ((uint32_t)txlen << 24) | 0xff;
		op = (uint16_t)((3 << 13) | rxlen);
	} else {
		REG(HS_PROF_MODE(prof)) = 0xff;
		op = (uint16_t)((2 << 13) | txlen);
	}
	HS_FIFO[0] = (uint8_t)(op >> 8);
	HS_FIFO[1] = (uint8_t)op;
	for (i = 0; i < txlen; i++)
		HS_FIFO[2 + i] = tx[i];
	REG(HS_PP0_COMMAND) = (0 << 12) | (prof << 8) | 1;
	for (n = 0; n < 20000; n++) {
		st = REG(HS_INT_STATUS);
		if (st & 1)
			break;
		udelay(5);
	}
	if ((st & 1) == 0 || (st & 0x16) != 0)
		return -1;
	for (i = 0; i < rxlen; i++)
		rx[i] = HS_FIFO[i];
	return 0;
}

static int
feature(uint8_t reg)
{
	const uint8_t cmd[2] = { 0x0f, reg };
	uint8_t v;

	if (spi(cmd, 2, &v, 1) != 0)
		return -1;
	return v;
}

static int
flash_id(void)
{
	const uint8_t cmd[2] = { 0x9f, 0 };
	uint8_t id[3] = { 0, 0, 0 };

	(void)spi(cmd, 2, id, 3);
	puts("spboot1: flash id ");
	puthex(id[0], 2); puthex(id[1], 2); puthex(id[2], 2);
	puts(prof ? " (profile 1)\n" : " (profile 0)\n");
	return id[0] == 0xef && id[1] == 0xaa && id[2] == 0x21;
}

static void
hs_show(void)
{

	puts("spboot1: hs-spi global "); puthex(REG(HS_GLOBAL), 8);
	puts(" profile 0 "); puthex(REG(HS_PROF_CLK(0)), 8);
	putc(' '); puthex(REG(HS_PROF_SIGNAL(0)), 8);
	putc(' '); puthex(REG(HS_PROF_MODE(0)), 8);
	puts(" profile 1 "); puthex(REG(HS_PROF_CLK(1)), 8);
	putc(' '); puthex(REG(HS_PROF_SIGNAL(1)), 8);
	putc('\n');
}

/*
 * Find a setting in which the chip answers with its ID:
 *  1. profile 1 as the stock Linux sets it up (tested from RAM),
 *  2. the same with the global register as under the stock Linux,
 *  3. profile 0 untouched, as whoever started us left it.
 */
static int
flash_ok(void)
{
	uint32_t global;

#ifdef QEMU_TEST
	return 1;
#endif
	hs_show();
	REG(HS_INT_MASK) = 0;
	global = REG(HS_GLOBAL);
	prof = 1;
	REG(HS_PROF_CLK(1)) = PROF1_CLK_VAL;
	REG(HS_PROF_SIGNAL(1)) = PROF1_SIG_VAL;
	if (!flash_id()) {
		REG(HS_GLOBAL) = GLOBAL_VAL;
		puts("spboot1: with the stock global value:\n");
		if (!flash_id()) {
			REG(HS_GLOBAL) = global;
			prof = 0;
			if (!flash_id()) {
				puts("spboot1: flash does not answer\n");
				return 0;
			}
		}
	}
	puts("spboot1: flash protection ");
	puthex((uint32_t)feature(0xa0), 2);
	putc('\n');
	return 1;
}

static int
wait_ready(int tries)
{
	int i, st;

	for (i = 0; i < tries; i++) {
		if ((st = feature(0xc0)) < 0)
			return -1;
		if ((st & ST_BUSY) == 0)
			return st;
		udelay(10);
	}
	return -1;
}

#ifdef QEMU_TEST
/* tests: blocks 352 to 425 at 64 MB in the memory, then block 900 */
static volatile uint8_t *
qemu_page(int page)
{
	const int block = page / 64;

	return (volatile uint8_t *)0xa4000000u + (uint32_t)(((block == 900 ?
	    426 : block) - 352) * 64 + page % 64) * 2048;
}
#endif

/* n bytes from the start of a page */
static int
page_read(int page, uint8_t *buf, size_t n)
{
#ifdef QEMU_TEST
	volatile uint8_t *q = qemu_page(page);

	while (n-- > 0)
		*buf++ = *q++;
	return 0;
#endif
	uint8_t cmd[4];
	size_t off, k;
	int st;

	cmd[0] = 0x13; cmd[1] = 0;
	cmd[2] = (uint8_t)(page >> 8); cmd[3] = (uint8_t)page;
	if (spi(cmd, 4, NULL, 0) != 0 || (st = wait_ready(2000)) < 0 ||
	    (st & 0x20) != 0)		/* ECC: could not be corrected */
		return -1;
	for (off = 0; off < n; off += k) {
		k = n - off < 256 ? n - off : 256;
		cmd[0] = 0x03; cmd[1] = (uint8_t)(off >> 8);
		cmd[2] = (uint8_t)off; cmd[3] = 0;
		if (spi(cmd, 4, buf + off, k) != 0)
			return -1;
	}
	return 0;
}

/* CFE turns the ECC of the chip off; NetBSD and we want it on */
static int
ecc_on(void)
{
#ifdef QEMU_TEST
	return 0;
#endif
	const uint8_t cmd[3] = { 0x1f, 0xb0, 0x18 };

	if (feature(0xb0) == 0x18)
		return 0;
	if (spi(cmd, 3, NULL, 0) != 0)
		return -1;
	return feature(0xb0) == 0x18 ? 0 : -1;
}

static int	set_protection(uint8_t);

/* for bootlog.c; the only pages this program writes are those of block 900 */
int
bl_read(int page, uint8_t *buf)
{

	return page_read(BL_BLOCK * 64 + page, buf, BL_SIZE);
}

int
bl_program(int page, const uint8_t *buf)
{
	const uint8_t wren = 0x06, wrdi = 0x04;
	const int p = BL_BLOCK * 64 + page;
	uint8_t cmd[3 + BL_SIZE], back[BL_SIZE];
	int i, st;

	if (page < 1 || page >= BL_PAGES || p / 64 != BL_BLOCK)
		return -1;
#ifdef QEMU_TEST
	for (i = 0; i < BL_SIZE; i++)
		qemu_page(p)[i] = buf[i];
	return 0;
#endif
	if (feature(0xa0) != 0 && set_protection(0) != 0)
		return -1;
	if (spi(&wren, 1, NULL, 0) != 0)
		return -1;
	cmd[0] = 0x02; cmd[1] = 0; cmd[2] = 0;	/* the rest becomes ff */
	for (i = 0; i < BL_SIZE; i++)
		cmd[3 + i] = buf[i];
	st = feature(0xc0);
	if (st < 0 || (st & (ST_WEL | ST_BUSY)) != ST_WEL ||
	    spi(cmd, sizeof(cmd), NULL, 0) != 0) {
		(void)spi(&wrdi, 1, NULL, 0);
		return -1;
	}
	cmd[0] = 0x10; cmd[1] = 0;
	cmd[2] = (uint8_t)(p >> 8); cmd[3] = (uint8_t)p;
	if (spi(cmd, 4, NULL, 0) != 0) {
		(void)spi(&wrdi, 1, NULL, 0);
		return -1;
	}
	if ((st = wait_ready(1000)) < 0 || (st & 0x08) != 0)
		return -1;
	if (bl_read(page, back) != 0)
		return -1;
	for (i = 0; i < BL_SIZE; i++)
		if (back[i] != buf[i])
			return -1;
	return 0;
}

int
bl_head_crc(uint32_t *crc)
{
	uint8_t h[64];

	if (page_read(425 * 64, h, sizeof(h)) != 0)
		return -1;
	*crc = (uint32_t)h[0x3c] << 24 | (uint32_t)h[0x3d] << 16 |
	    (uint32_t)h[0x3e] << 8 | h[0x3f];
	return 0;
}

uint32_t
bl_crc32(const uint8_t *p, size_t n)
{

	return crc32(p, n);
}

/*
 * Start B.  It is a whole image with a first stage of its own; that one is
 * told that it was started from here and does not look at the log.
 * Returns when B is no good.
 */
static void
start_b(const struct bl_b *b)
{
	uint8_t *in = (uint8_t *)B_BUF;
	const uint8_t *img = (const uint8_t *)B_LOAD;
	uint32_t off, raw;
	int r;

	puts("spboot1: reading the system before it ");
	for (off = 0; off < b->len; off += 2048) {
		if (page_read((int)((b->addr + off) / 2048), in + off, 2048)
		    != 0) {
			puts(" read error\n");
			return;
		}
		if (off % 0x40000 == 0)
			putc('.');
	}
	putc('\n');
	/* load address, entry, length; then the stream as CFE takes it */
	raw = (uint32_t)in[17] | (uint32_t)in[18] << 8 |
	    (uint32_t)in[19] << 16 | (uint32_t)in[20] << 24;
	if (crc32(in, b->len) != b->crc || raw < 1024 || raw > B_MAX) {
		puts("spboot1: it is damaged\n");
		return;
	}
	r = lzma_decode(in + 25, b->len - 25, in[12], (uint8_t *)B_LOAD, raw,
	    probs, LZMA_NPROBS);
	if (r != 0 || *(const uint32_t *)(img + 8) != 0x53504231u) {
		puts("spboot1: it does not unpack\n");
		return;
	}
	puts("spboot1: starting it\n");
	udelay(20000);
	jump_to(B_LOAD, CHAINED);
}

static int
set_protection(uint8_t v)
{
	const uint8_t cmd[3] = { 0x1f, 0xa0, v };

	if (spi(cmd, 3, NULL, 0) != 0)
		return -1;
	return feature(0xa0) == v ? 0 : -1;
}

/* are the first bytes of the block's first page all 0xff? */
static int
block_blank(int block)
{
	const int page = block * 64;
	uint8_t cmd[4], buf[64];
	int i, st = ST_BUSY;

	cmd[0] = 0x13; cmd[1] = 0;
	cmd[2] = (uint8_t)(page >> 8); cmd[3] = (uint8_t)page;
	if (spi(cmd, 4, NULL, 0) != 0)
		return -1;
	for (i = 0; i < 2000 && (st & ST_BUSY); i++) {
		udelay(10);
		if ((st = feature(0xc0)) < 0)
			return -1;
	}
	if (st & ST_BUSY)
		return -1;
	cmd[0] = 0x03; cmd[1] = 0; cmd[2] = 0; cmd[3] = 0;
	if (spi(cmd, 4, buf, sizeof(buf)) != 0)
		return -1;
	for (i = 0; i < (int)sizeof(buf); i++)
		if (buf[i] != 0xff)
			return 0;
	return 1;
}

static int
erase_block(int block)
{
	const uint8_t wren = 0x06, wrdi = 0x04;
	const int page = block * 64;
	uint8_t cmd[4];
	int i, st;

	if (block != ERASE_BLOCK)	/* the only block this program erases */
		return -1;
	if (feature(0xa0) != 0 && set_protection(0) != 0) {
		puts("spboot1: cannot clear the write protection\n");
		return -1;
	}
	if (spi(&wren, 1, NULL, 0) != 0)
		return -1;
	st = feature(0xc0);
	if (st < 0 || (st & (ST_WEL | ST_BUSY)) != ST_WEL) {
		(void)spi(&wrdi, 1, NULL, 0);
		return -1;
	}
	cmd[0] = 0xd8; cmd[1] = 0;
	cmd[2] = (uint8_t)(page >> 8); cmd[3] = (uint8_t)page;
	if (cmd[2] != (uint8_t)((ERASE_BLOCK * 64) >> 8) ||
	    cmd[3] != (uint8_t)(ERASE_BLOCK * 64)) {
		(void)spi(&wrdi, 1, NULL, 0);
		return -1;
	}
	if (spi(cmd, 4, NULL, 0) != 0) {
		(void)spi(&wrdi, 1, NULL, 0);
		return -1;
	}
	for (i = 0; i < 4000; i++) {		/* 200 ms at most */
		udelay(50);
		if ((st = feature(0xc0)) < 0)
			return -1;
		if ((st & ST_BUSY) == 0)
			return (st & ST_EFAIL) ? -1 : 0;
	}
	return -1;
}

static int
erase_checked(void)
{
	int r, try;

	for (try = 0; try < 3; try++) {
		r = erase_block(ERASE_BLOCK);
		if (r == 0)
			r = block_blank(ERASE_BLOCK) == 1 ? 0 : -1;
		if (r == 0)
			return 0;
		puts("spboot1: erase did not work, status ");
		puthex((uint32_t)feature(0xc0), 2);
		putc('\n');
		udelay(100000);
	}
	return -1;
}

static void
soc_reset(void)
{

	puts("spboot1: restarting; the stock firmware should start\n");
	udelay(200000);
	REG(SOFTRST) = 1;
	for (;;)
		continue;
}

#ifdef MONITOR
/*
 * Last resort when the erase cannot be done: a few commands on the serial
 * console, so that the flash controller can be examined and the erase
 * tried again by hand.  Numbers are hexadecimal.
 */
static int
gethex(const char **pp, uint32_t *v)
{
	const char *p = *pp;
	int n = 0, d;

	while (*p == ' ')
		p++;
	for (*v = 0;; p++, n++) {
		if (*p >= '0' && *p <= '9')
			d = *p - '0';
		else if (*p >= 'a' && *p <= 'f')
			d = *p - 'a' + 10;
		else
			break;
		*v = (*v << 4) | (uint32_t)d;
	}
	*pp = p;
	return n > 0 && n <= 8;
}

static void
monitor(void)
{
	char line[40];
	const char *p;
	uint32_t a, v;
	int n, c;

	puts("spboot1: monitor.  p ADDR  w ADDR VAL  s (show)  0/1 (profile)"
	    "  i (id)  u (unprotect)  e (erase)  x (reset)\n");
	for (;;) {
		puts("spboot1> ");
		for (n = 0;;) {
			while ((c = getc()) < 0)
				continue;
			if (c == '\r' || c == '\n')
				break;
			if (n < (int)sizeof(line) - 1 && c >= ' ' && c < 127) {
				line[n++] = (char)c;
				putc(c);
			}
		}
		line[n] = '\0';
		putc('\n');
		p = line + 1;
		switch (line[0]) {
		case 'p':
			if (!gethex(&p, &a) || (a & 3))
				break;
			puthex(a, 8); puts(": "); puthex(REG(a), 8);
			putc('\n');
			continue;
		case 'w':
			if (!gethex(&p, &a) || (a & 3) || !gethex(&p, &v))
				break;
			REG(a) = v;
			continue;
		case 's':
			hs_show();
			continue;
		case '0':
		case '1':
			prof = (uint32_t)(line[0] - '0');
			continue;
		case 'i':
			(void)flash_id();
			puts("protection "); puthex((uint32_t)feature(0xa0), 2);
			puts(" status "); puthex((uint32_t)feature(0xc0), 2);
			putc('\n');
			continue;
		case 'u':
			puts(set_protection(0) == 0 ? "ok\n" : "failed\n");
			continue;
		case 'e':
			puts(erase_checked() == 0 ?
			    "spboot1: erased and read back blank\n" :
			    "spboot1: ERASE FAILED\n");
			continue;
		case 'x':
			soc_reset();
		case '\0':
			continue;
		}
		puts("?\n");
	}
}
#endif

uint32_t c0_status(void), c0_cause(void), c0_epc(void), c0_prid(void);
uint32_t c0_config(void), c0_config1(void), c0_compare(void);
uint32_t c0_index(void), c0_random(void), c0_context(void);
uint32_t c0_pagemask(void), c0_wired(void), c0_entryhi(void);
uint32_t c0_brcm0(void), c0_brcm1(void), c0_brcm2(void), c0_brcm3(void);
uint32_t c0_brcm6(void);
void	c0_set_status(uint32_t);
void	c0_set_compare(uint32_t), c0_set_brcm2(uint32_t), tlb_clear_all(void);
void	flush_caches(void);
void	do_break(void), do_tlbmiss(void);
extern uint32_t vec_stub[], vec_stub_end[];
volatile uint32_t exc_seen[4];	/* count, vector, cause, epc */

static void
show(const char *name, uint32_t v)
{

	putc(' '); puts(name); putc('='); puthex(v, 8);
}

#ifndef QEMU_TEST
/*
 * What state did whoever started us leave the CPU in, and do exceptions
 * reach the normal vectors?  Compared between a start from the stock
 * Linux and a start from CFE.
 */
static void
diagnose(void)
{
	/* 0x0c hangs the CPU when read (seen under the stock Linux state) */
	static const uint8_t off[] = { 0x00, 0x04, 0x08, 0x1c, 0x20, 0x30 };
	uint32_t cbr, i;

	puts("spboot1: cp0");
	show("status", c0_status()); show("cause", c0_cause());
	show("epc", c0_epc()); show("prid", c0_prid());
	show("config", c0_config()); show("config1", c0_config1());
	show("compare", c0_compare()); show("count", read_count());
	puts("\nspboot1: tlb");
	show("index", c0_index()); show("random", c0_random());
	show("context", c0_context()); show("pagemask", c0_pagemask());
	show("wired", c0_wired()); show("entryhi", c0_entryhi());
	show("wdt", REG(0xb00000e8)); show("wdtctl", REG(0xb00000ec));
	puts("\nspboot1: brcm");
	show("cfg0", c0_brcm0()); show("cmt_intr", c0_brcm1());
	show("cmt_ctrl", c0_brcm2()); show("cmt_local", c0_brcm3());
	cbr = c0_brcm6();
	show("cbr", cbr);
	putc('\n');
	cbr &= 0xfffc0000u;
	if (cbr == 0xff400000u || cbr == 0xbfa00000u) {
		puts("spboot1: core regs");
		for (i = 0; i < sizeof(off); i++) {
			putc(' '); puthex(off[i], 2); putc(':');
			puthex(REG(cbr + off[i]), 8);
		}
		putc('\n');
	}
	puts("spboot1: irq status "); puthex(REG(0xb0000010u), 8);
	putc(' '); puthex(REG(0xb0000014u), 8);
	puts(" mask "); puthex(REG(0xb0000020u), 8);
	putc(' '); puthex(REG(0xb0000024u), 8);
	putc('\n');
}
#endif

static void
exc_test(void)
{
	static const uint32_t vec[3] = { 0x80000000u, 0x80000180u,
	    0x80000200u };
	uint32_t sr, i, j, n;

	/* exception test: our stubs at the three normal vectors */
	n = (uint32_t)(vec_stub_end - vec_stub);
	for (i = 0; i < 3; i++) {
		for (j = 0; j < n; j++)
			((uint32_t *)vec[i])[j] = vec_stub[j];
		((uint32_t *)vec[i])[n - 1] |= i;	/* li k1, i */
	}
	flush_caches();
	sr = c0_status();
	c0_set_status(sr & ~0x00400007u);	/* BEV, ERL, EXL, IE off */
	exc_seen[0] = 0;
	puts("spboot1: exception test: break ...");
	do_break();
	show("count", exc_seen[0]); show("vector", exc_seen[1]);
	show("cause", exc_seen[2]); show("epc", exc_seen[3]);
	puts("\nspboot1: exception test: tlb miss ...");
	do_tlbmiss();
	show("count", exc_seen[0]); show("vector", exc_seen[1]);
	show("cause", exc_seen[2]); show("epc", exc_seen[3]);
	putc('\n');
	c0_set_status(sr);
}

/* the user asked for the stock firmware */
static void
back_to_stock(int flash)
{
	int r;

#ifdef QEMU_TEST
	stop("spboot1: (stock)\n");
#endif
	puts("\nspboot1: erasing flash block ");
	puthex(ERASE_BLOCK, 3);
	puts(" (hex)\n");
	if (!flash) {
		puts("spboot1: flash not recognised, nothing erased\n");
#ifdef MONITOR
		monitor();
#endif
		stop("");
	}
#ifdef TEST_PROTECT
	/* test only: start from the power-on state of the chip */
	r = set_protection(0x7c);
	puts(r == 0 ? "spboot1: test: protection set to 7c\n" :
	    "spboot1: test: could not set protection\n");
#endif
	r = erase_checked();
	puts(r == 0 ? "spboot1: erased and read back blank\n" :
	    "spboot1: ERASE FAILED\n");
#ifdef AFTER_ERASE_CONTINUE
	puts("spboot1: test build, starting the kernel anyway\n");
#else
	if (r != 0) {
#ifdef MONITOR
		monitor();
#endif
		stop("");
	}
	soc_reset();
#endif
}

void
main(uint32_t from)
{
	static const char word[] = "stock";
	const struct payload *ph = (const struct payload *)_payload;
	const uint8_t *comp = (const uint8_t *)(ph + 1);
	uint32_t i, j, c, t0;
	int flash, r, got = 0, ch, secs, tries, watch = 0;
	struct bl_b b;

#ifndef QEMU_TEST
	REG(WDT_CTL) = 0xee00;
	REG(WDT_CTL) = 0x00ee;
	REG(WDT_COUNT) = 0;
#endif
	for (i = (uint32_t)__bss_start; i < (uint32_t)__bss_end; i += 4)
		*(uint32_t *)i = 0;
	for (i = 0; i < 256; i++) {
		c = i;
		for (j = 0; j < 8; j++)
			c = (c & 1) ? 0xedb88320u ^ (c >> 1) : c >> 1;
		crctab[i] = c;
	}

	puts("\n\nspboot1: NetBSD first stage (" BUILD ")\n");
#ifdef AUTO_REVERT
	/* test image: no kernel, erase the head (or scratch block), reset */
	puts("spboot1: self-reverting test image\n");
	back_to_stock(flash_ok());
	stop("");
#endif
	if (ph->magic != PAYLOAD_MAGIC)
		stop("spboot1: no kernel in this image\n");
	flash = flash_ok();

	while (getc() >= 0)		/* drop what was typed before */
		continue;
	puts("spboot1: type \"stock\" now to go back to the stock "
	    "firmware ");
	for (secs = WAIT_SECS; secs > 0; secs--) {
		putc('0' + secs);
		putc(' ');
		t0 = read_count();
		while (read_count() - t0 < COUNT_HZ) {
			if ((ch = getc()) < 0)
				continue;
			if (ch == word[got]) {
				if (word[++got] == '\0') {
					back_to_stock(flash);
					goto boot;
				}
				secs = WAIT_SECS;	/* let them finish */
			} else
				got = (ch == word[0]);
		}
	}
	putc('\n');

	if (from == CHAINED)
		puts("spboot1: started in place of a newer system\n");
	else if (flash && ecc_on() == 0) {
		switch (bl_choose(&b, &tries)) {
		case BL_START_A:
			break;
		case BL_START_A_WATCHED:
			puts("spboot1: new system, try ");
			putc('0' + tries);
			puts(" of 3\n");
			watch = 1;
			break;
		case BL_START_B:
			puts("spboot1: the new system did not come up\n");
			start_b(&b);
			/* FALLTHROUGH */
		case BL_START_STOCK:
			puts("spboot1: back to the stock firmware\n");
			back_to_stock(flash);
			break;
		}
	}
boot:
#ifndef QEMU_TEST
	diagnose();
#endif
	exc_test();
	puts("spboot1: kernel ");
	puthex(ph->complen, 8);
	puts(" -> ");
	puthex(ph->rawlen, 8);
	puts(" bytes at ");
	puthex(ph->load, 8);
	putc('\n');
	if (ph->load < 0x80001000u || ph->rawlen > 0x00f00000u ||
	    ph->load + ph->rawlen > (uint32_t)_start - 0x10000u ||
	    ph->complen > 0x00700000u)
		stop("spboot1: kernel does not fit\n");
	if (crc32(comp, ph->complen) != ph->compcrc)
		stop("spboot1: packed kernel is damaged\n");
	r = lzma_decode(comp, ph->complen, ph->props, (uint8_t *)ph->load,
	    ph->rawlen, probs, LZMA_NPROBS);
	if (r != 0) {
		puts("spboot1: unpack error ");
		puthex((uint32_t)-r, 1);
		stop("\n");
	}
	if (crc32((const uint8_t *)ph->load, ph->rawlen) != ph->rawcrc)
		stop("spboot1: unpacked kernel is damaged\n");
	puts("spboot1: kernel verified, starting at ");
	puthex(ph->entry, 8);
	puts("\n");
#ifdef EMULATE_CFE
	/*
	 * Started from the stock Linux, but hand the kernel the state that
	 * CFE was seen to leave, to look for what it depends on.
	 */
	puts("spboot1: emulating the state after CFE: irq");
	REG(0xb0000020u) = 0; REG(0xb0000024u) = 0;
	REG(0xb0000028u) = 0; REG(0xb000002cu) = 0;
	puts(" tlb");
	tlb_clear_all();
	puts(" cmt");
	c0_set_brcm2(c0_brcm2() & ~0x20u);
	puts(" compare");
	c0_set_compare(0xffffffffu);
	puts(" spi");
	REG(HS_GLOBAL) = 0x000d0000u;
	REG(HS_PROF_CLK(1)) = 0x00008100u;
	REG(HS_PROF_SIGNAL(1)) = 0x0001d004u;
	puts(" rac");
	if ((c0_brcm6() & 0xfffc0000u) == 0xff400000u) {
		REG(0xff400008u) = 0x80000000u;
		puts(".");
		REG(0xff400000u) = 0x02a07015u;
	}
	puts(" status\n");
	udelay(20000);
	c0_set_status(0);
#endif
	udelay(20000);			/* let the UART drain */
#ifndef QEMU_TEST
	if (watch) {
		REG(WDT_COUNT) = WDT_WATCH;
		REG(WDT_CTL) = 0xff00;
		REG(WDT_CTL) = 0x00ff;
	}
#endif
	jump_to(ph->entry, 0);
}

/* the compiler may call these */
void *memcpy(void *, const void *, size_t);
void *memset(void *, int, size_t);

void *
memcpy(void *d, const void *s, size_t n)
{
	uint8_t *dp = d;
	const uint8_t *sp = s;

	while (n-- > 0)
		*dp++ = *sp++;
	return d;
}

void *
memset(void *d, int c, size_t n)
{
	uint8_t *dp = d;

	while (n-- > 0)
		*dp++ = (uint8_t)c;
	return d;
}

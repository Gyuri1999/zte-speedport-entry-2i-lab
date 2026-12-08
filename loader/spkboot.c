/*
 * spkboot: boot a NetBSD kernel on the Speedport Entry 2i (BCM63381) from
 * the stock Linux 3.4.11-rt19, via insmod.  Nothing touches flash or CFE.
 *
 * Built without kernel headers; module layout as in spboot.c (read from the
 * stock bcm_enet.ko).
 *
 * Steps, all from init_module on TP0:
 *  1. Copy the flat kernel image (embedded below) into single Linux pages
 *     from __get_free_pages(), rejecting any page that lies inside the
 *     kernel's destination range [LOAD, LOAD + size), so the final copy can
 *     never overwrite a page it has not read yet.
 *  2. Send TP1 into park_other() with an IPI.  It turns interrupts off,
 *     reports, and waits for "go".
 *  3. TP0 turns interrupts off, writes a tiny park loop into PARK_PA (a
 *     page NetBSD leaves alone), says "go"; TP1 moves there and acks.
 *     The park loop spins on a mailbox word; storing an address there
 *     later releases TP1 (for SMP).
 *  4. The watchdog is stopped.  The trampoline (in a kmalloc buffer, run
 *     uncached) writes back and invalidates the whole D-cache, prints 'C',
 *     copies the pages to LOAD through KSEG1, reads them back and checks
 *     the word sum (stored after the page table): 'J' and on, or 'X' and
 *     stop.  Then it invalidates the whole I-cache and jumps to ENTRY.
 */

extern int printk(const char *fmt, ...);
extern void *__kmalloc(unsigned long size, unsigned int flags);
extern unsigned long __get_free_pages(unsigned int gfp, unsigned int order);
extern void free_pages(unsigned long addr, unsigned int order);
extern int smp_call_function(void (*func)(void *), void *info, int wait);

#define GFP_KERNEL	0xd0u
#define PAGE		4096ul
#define KSEG0_PA(v)	((unsigned long)(v) & 0x1ffffffful)
#define KSEG1(p)	((unsigned long)(p) | 0xa0000000ul)

#define UART0		0xb0000280ul
#define REG(o)		(*(volatile unsigned int *)(UART0 + (o)))
#define WDT_CTL		(*(volatile unsigned int *)0xb00000ecul)

/* Park page: last usable page; NetBSD's machdep keeps it out of UVM. */
#define PARK_PA		0x07ecd000ul
#define PARK_MAILBOX	0x100		/* TP1 jumps to a non-zero value */
#define PARK_ACK	0x104		/* TP1 writes PARK_MAGIC here */
#define PARK_MAGIC	0x5450314bu	/* "TP1K" */

#ifndef LOAD_ADDR
#error LOAD_ADDR
#endif
#ifndef ENTRY_ADDR
#error ENTRY_ADDR
#endif

int init_module(void);
void cleanup_module(void);

__asm__(
"	.section .rodata\n"
"	.balign 4\n"
"payload_start:\n"
"	.incbin \"" PAYLOAD "\"\n"
"	.balign 4\n"
"payload_end:\n"
"	.text\n"
"	.set push\n"
"	.set noreorder\n"
"	.set mips32\n"
/* UPUT c: wait for room in the UART0 TX FIFO, send c (uses t0, t9) */
"	.macro	UPUT ch\n"
"	lui	$t9, 0xb000\n"
"91:	lw	$t0, 0x288($t9)\n"
"	srl	$t0, $t0, 24\n"
"	andi	$t0, $t0, 0x1f\n"
"	sltiu	$t0, $t0, 14\n"
"	beqz	$t0, 91b\n"
"	nop\n"
"	li	$t0, \\ch\n"
"	sw	$t0, 0x294($t9)\n"
"	.endm\n"
"	.balign 4\n"
/*
 * tramp(a0 = KSEG1 address of page table, a1 = page count,
 *       a2 = KSEG1 destination, a3 = entry)
 */
"tramp_start:\n"
"	move	$t8, $a2\n"
	/* 1. write back + invalidate D-cache: 32 KB, 16-byte lines */
"	lui	$t0, 0x8000\n"
"	lui	$t1, 0x8000\n"
"	ori	$t1, $t1, 0x8000\n"
"1:	cache	0x01, 0($t0)\n"
"	addiu	$t0, $t0, 16\n"
"	bne	$t0, $t1, 1b\n"
"	nop\n"
"	sync\n"
"	UPUT	0x43\n"			/* 'C': caches flushed, copying */
	/* 2. copy pages through KSEG1 */
"	lui	$t3, 0x2000\n"
"2:	beqz	$a1, 5f\n"
"	nop\n"
"	lw	$t2, 0($a0)\n"
"	or	$t2, $t2, $t3\n"
"	li	$t4, 1024\n"
"3:	lw	$t5, 0($t2)\n"
"	addiu	$t2, $t2, 4\n"
"	sw	$t5, 0($a2)\n"
"	addiu	$t4, $t4, -1\n"
"	bnez	$t4, 3b\n"
"	addiu	$a2, $a2, 4\n"
"	addiu	$a0, $a0, 4\n"
"	b	2b\n"
"	addiu	$a1, $a1, -1\n"
	/* 3. read the destination back and compare the word sum */
"5:	lw	$t7, 0($a0)\n"
"	move	$t2, $t8\n"
"	move	$t6, $zero\n"
"8:	beq	$t2, $a2, 9f\n"
"	nop\n"
"	lw	$t5, 0($t2)\n"
"	addu	$t6, $t6, $t5\n"
"	b	8b\n"
"	addiu	$t2, $t2, 4\n"
"9:	beq	$t6, $t7, 10f\n"
"	nop\n"
"	UPUT	0x58\n"			/* 'X': copy is wrong, stop */
"11:	b	11b\n"
"	nop\n"
"10:	UPUT	0x4a\n"			/* 'J': copy verified, jumping */
	/* 4. invalidate I-cache: 64 KB, 16-byte lines */
"	lui	$t0, 0x8000\n"
"	lui	$t1, 0x8001\n"
"6:	cache	0x00, 0($t0)\n"
"	addiu	$t0, $t0, 16\n"
"	bne	$t0, $t1, 6b\n"
"	nop\n"
"	sync\n"
"	jr	$a3\n"
"	nop\n"
"tramp_end:\n"
/* Park loop, copied to PARK_PA and run uncached by TP1. */
"park_start:\n"
"	lui	$t1, 0xa7ec\n"
"	ori	$t1, $t1, 0xd000\n"
"	lui	$t2, 0x5450\n"
"	ori	$t2, $t2, 0x314b\n"
"	sw	$t2, 0x104($t1)\n"
"7:	lw	$t0, 0x100($t1)\n"
"	beqz	$t0, 7b\n"
"	nop\n"
"	jr	$t0\n"
"	nop\n"
"park_end:\n"
"	.set pop\n"
);
extern const unsigned char payload_start[], payload_end[];
extern const unsigned char tramp_start[], tramp_end[];
extern const unsigned char park_start[], park_end[];

static volatile int tp1_parked, tp1_go;

static void
uputc(int c)
{
	while (((REG(0x08) >> 24) & 0x1f) >= 14)
		continue;
	REG(0x14) = (unsigned int)c & 0xff;
}

static void
uputs(const char *s)
{
	for (; *s != '\0'; s++) {
		if (*s == '\n')
			uputc('\r');
		uputc(*s);
	}
}

static void
irq_off(void)
{
	unsigned int sr;

	__asm__ volatile("mfc0 %0, $12" : "=r"(sr));
	sr &= ~0x1u;
	__asm__ volatile("mtc0 %0, $12\n\t.set push\n\t.set mips32r2\n\tehb\n\t.set pop"
	    : : "r"(sr));
}

/*
 * Write back (and invalidate) the D-cache lines of [va, va + len), so that
 * code stored through KSEG0 can be run through KSEG1.
 */
static void
dcache_wb(unsigned long va, unsigned long len)
{
	unsigned long a;

	for (a = va & ~15ul; a < va + len; a += 16)
		__asm__ volatile("cache 0x15, 0(%0)" : : "r"(a) : "memory");
	__asm__ volatile("sync" : : : "memory");
}

static int
overlaps(unsigned long pa, unsigned long len, unsigned long lo,
    unsigned long hi)
{
	return pa < hi && pa + len > lo;
}

/* TP1, from the IPI. */
static void
park_other(void *arg)
{
	(void)arg;
	irq_off();
	tp1_parked = 1;
	while (!tp1_go)
		continue;
	((void (*)(void))KSEG1(PARK_PA))();
}

int
init_module(void)
{
	const unsigned long plen = (unsigned long)(payload_end - payload_start);
	const unsigned long npages = (plen + PAGE - 1) / PAGE;
	const unsigned long dlo = KSEG0_PA(LOAD_ADDR);
	const unsigned long dhi = dlo + npages * PAGE;
	const unsigned long tlen = (unsigned long)(tramp_end - tramp_start);
	const unsigned long klen = (unsigned long)(park_end - park_start);
	unsigned long *table, *reject, i, nrej = 0, n;
	unsigned int sum = 0;
	unsigned char *tramp;
	volatile unsigned int *park = (volatile unsigned int *)KSEG1(PARK_PA);

	printk("<0>spkboot: kernel %lu bytes, %lu pages, load %#lx entry %#lx\n",
	    plen, npages, (unsigned long)LOAD_ADDR, (unsigned long)ENTRY_ADDR);

	if (overlaps(PARK_PA, PAGE, dlo, dhi)) {
		printk("<0>spkboot: kernel would cover the park page\n");
		return -22;
	}

	table = __kmalloc((npages + 1) * sizeof(*table), GFP_KERNEL);
	reject = __kmalloc(4096 * sizeof(*reject), GFP_KERNEL);
	tramp = __kmalloc(tlen, GFP_KERNEL);
	if (table == 0 || reject == 0 || tramp == 0)
		return -12;
	if (overlaps(KSEG0_PA(table), (npages + 1) * sizeof(*table), dlo, dhi) ||
	    overlaps(KSEG0_PA(tramp), tlen, dlo, dhi)) {
		printk("<0>spkboot: loader buffers inside destination\n");
		return -16;
	}

	/* 1. stage the image in pages outside the destination */
	for (i = 0; i < npages; ) {
		unsigned long p = __get_free_pages(GFP_KERNEL, 0);
		const unsigned char *src;
		unsigned char *dst;

		if (p == 0) {
			printk("<0>spkboot: out of pages at %lu\n", i);
			goto fail;
		}
		if (overlaps(KSEG0_PA(p), PAGE, dlo, dhi) ||
		    overlaps(KSEG0_PA(p), PAGE, PARK_PA, PARK_PA + PAGE)) {
			if (nrej == 4096)
				goto fail;
			reject[nrej++] = p;	/* keep it so it is not reused */
			continue;
		}
		src = payload_start + i * PAGE;
		dst = (unsigned char *)p;
		for (n = 0; n < PAGE; n++)
			dst[n] = (i * PAGE + n < plen) ? src[n] : 0;
		for (n = 0; n < PAGE / 4; n++)
			sum += ((const unsigned int *)p)[n];
		table[i++] = p;
	}
	table[npages] = sum;	/* checked by the trampoline */
	for (n = 0; n < tlen; n++)
		tramp[n] = tramp_start[n];

	printk("<0>spkboot: staged (%lu pages skipped), parking TP1\n", nrej);

	/* 2. TP1 off to park_other() */
	smp_call_function(park_other, 0, 0);
	for (n = 0; n < 100000000ul && !tp1_parked; n++)
		continue;
	if (!tp1_parked) {
		uputs("spkboot: TP1 did not respond, staying in Linux\n");
		/* pages stay allocated: TP1 may still arrive */
		return -16;
	}

	/* 3. Linux is over from here on. */
	irq_off();
	for (n = 0; n < klen / 4; n++)
		park[n] = ((const unsigned int *)park_start)[n];
	park[PARK_MAILBOX / 4] = 0;
	park[PARK_ACK / 4] = 0;
	tp1_go = 1;
	for (n = 0; n < 100000000ul && park[PARK_ACK / 4] != PARK_MAGIC; n++)
		continue;
	if (park[PARK_ACK / 4] != PARK_MAGIC)
		uputs("spkboot: no ack from TP1 (continuing)\n");
	else
		uputs("spkboot: TP1 parked at 0x07ecd000\n");

	/* Linux kicked the watchdog; nobody will until NetBSD stops it. */
	WDT_CTL = 0xee00;
	WDT_CTL = 0x00ee;
	uputs("spkboot: watchdog off, copying kernel: ");

	/* the trampoline was written through the cache but runs uncached */
	dcache_wb((unsigned long)tramp, tlen);

	/* 4. trampoline, uncached */
	((void (*)(unsigned long, unsigned long, unsigned long, unsigned long))
	    KSEG1(tramp))(KSEG1(table), npages, KSEG1(LOAD_ADDR), ENTRY_ADDR);
	for (;;)
		continue;

fail:
	for (n = 0; n < i; n++)
		free_pages(table[n], 0);
	for (n = 0; n < nrej; n++)
		free_pages(reject[n], 0);
	return -12;
}

void
cleanup_module(void)
{
}

struct sp_module {
	unsigned char	pad0[0x0c];
	char		name[0xbc - 0x0c];
	int		(*init)(void);
	unsigned char	pad1[0x134 - 0xc0];
	void		(*exit)(void);
	unsigned char	pad2[0x13c - 0x138];
};

struct sp_module __this_module
    __attribute__((section(".gnu.linkonce.this_module"))) = {
	.name = "spkboot",
	.init = init_module,
	.exit = cleanup_module,
};

static const char mi_license[]
    __attribute__((section(".modinfo"), used, aligned(1))) = "license=GPL";
static const char mi_vermagic[]
    __attribute__((section(".modinfo"), used, aligned(1))) =
    "vermagic=3.4.11-rt19 SMP preempt mod_unload MIPS32_R1 32BIT ";

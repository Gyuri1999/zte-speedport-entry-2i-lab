/*
 * spboot: use the Speedport Entry 2i's stock Linux (3.4.11-rt19, Broadcom
 * BCM63381, SMP) as a boot loader.  Adapted from h108n-netbsd/loader/h108boot.c.
 * Nothing here touches the flash or CFE; a power cycle undoes everything.
 *
 * Built without kernel headers.  What the kernel needs from a module was read
 * out of the stock bcm_enet.ko:
 *   - .modinfo vermagic "3.4.11-rt19 SMP preempt mod_unload MIPS32_R1 32BIT "
 *     (CONFIG_MODVERSIONS is off, so no symbol CRCs)
 *   - .gnu.linkonce.this_module: 0x13c bytes, name at 0x0c,
 *     init pointer at 0xbc, exit pointer at 0x134
 *
 * STAGE=1  printk + one line straight into the UART FIFO, report the thread
 *          we run on, return 0 (module stays loaded; rmmod works).
 * STAGE=2  park the other hardware thread, leave Linux, jump to a
 *          position-independent payload where it sits.
 * STAGE=3  as 2, but copy the payload to LOAD_ADDR and jump to ENTRY_ADDR.
 *
 * After "leaving Linux" everything runs through KSEG1 (uncached).
 */

extern int printk(const char *fmt, ...);
extern void *__kmalloc(unsigned long size, unsigned int flags);
extern int smp_call_function(void (*func)(void *), void *info, int wait);

#define GFP_KERNEL	0xd0u		/* __GFP_WAIT | __GFP_IO | __GFP_FS */
#define KSEG1(p)	((unsigned long)(p) | 0x20000000ul)

/* BCM63381 UART0, KSEG1 alias; layout from the running kernel's driver. */
#define UART0		0xb0000280ul
#define UART_MCTL	0x08		/* TX FIFO fill level in bits 24..28 */
#define UART_FIFO	0x14
#define REG(o)		(*(volatile unsigned int *)(UART0 + (o)))

#ifndef STAGE
#define STAGE 1
#endif
#ifndef LOAD_ADDR
#define LOAD_ADDR 0xa0010000ul
#endif
#ifndef ENTRY_ADDR
#define ENTRY_ADDR LOAD_ADDR
#endif

int init_module(void);
void cleanup_module(void);

static void
uputc(int c)
{
	while (((REG(UART_MCTL) >> 24) & 0x1f) >= 14)
		continue;
	REG(UART_FIFO) = (unsigned int)c & 0xff;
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

/* CP0 $22 select 3 bit 31 = thread (TP) id on BMIPS4350, per 63381_cpu.h. */
static unsigned int
tp_id(void)
{
	unsigned int v;

	__asm__ volatile(".set push\n.set mips32\nmfc0 %0, $22, 3\n.set pop"
	    : "=r"(v));
	return v >> 31;
}

#if STAGE >= 2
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
"	.balign 4\n"
/* tramp(dest, src, len, entry): copy len bytes (multiple of 4), jump. */
"tramp_start:\n"
"1:	beqz	$a2, 2f\n"
"	nop\n"
"	lw	$t0, 0($a1)\n"
"	addiu	$a1, $a1, 4\n"
"	sw	$t0, 0($a0)\n"
"	addiu	$a0, $a0, 4\n"
"	b	1b\n"
"	addiu	$a2, $a2, -4\n"
"2:	jr	$a3\n"
"	nop\n"
"tramp_end:\n"
/* park loop for the other thread: spins forever, uncached, irqs off. */
"park_start:\n"
"3:	b	3b\n"
"	nop\n"
"park_end:\n"
"	.set pop\n"
);
extern const unsigned char payload_start[], payload_end[];
extern const unsigned char tramp_start[], tramp_end[];
extern const unsigned char park_start[], park_end[];

static volatile unsigned long park_addr;
static volatile int parked;	/* both threads share the L1 caches: coherent */

static void
copy_uncached(volatile unsigned char *dst, const unsigned char *src,
    unsigned long n)
{
	while (n-- > 0)
		*dst++ = *src++;
}

/* MIPS32: clear Status.IE (no 'di' on MIPS32R1). */
static void
irq_off(void)
{
	unsigned int sr;

	__asm__ volatile("mfc0 %0, $12" : "=r"(sr));
	sr &= ~0x1u;
	__asm__ volatile("mtc0 %0, $12\n\tehb" : : "r"(sr));
}

/* Runs on the other thread via an IPI: interrupts off, jump into park loop. */
static void
park_other(void *arg)
{
	(void)arg;
	irq_off();
	uputs("spboot: other thread parked\n");
	parked = 1;
	((void (*)(void))park_addr)();
}
#endif

int
init_module(void)
{
#if STAGE == 1
	printk("<0>spboot: stage 1, module built with the NetBSD toolchain, TP%u\n",
	    tp_id());
	uputs("spboot: direct UART write from module code OK\n");
	return 0;
#else
	unsigned long plen = (unsigned long)(payload_end - payload_start);
	unsigned long tlen = (unsigned long)(tramp_end - tramp_start);
	unsigned long klen = (unsigned long)(park_end - park_start);
	unsigned char *buf, *ubuf;
	void (*tramp)(unsigned long, unsigned long, unsigned long, unsigned long);

	buf = __kmalloc(klen + tlen + plen, GFP_KERNEL);
	if (buf == 0)
		return -12;		/* -ENOMEM */
	ubuf = (unsigned char *)KSEG1(buf);

	copy_uncached(ubuf, park_start, klen);
	copy_uncached(ubuf + klen, tramp_start, tlen);
	copy_uncached(ubuf + klen + tlen, payload_start, plen);
	park_addr = (unsigned long)ubuf;

	printk("<0>spboot: stage %d on TP%u, payload %lu bytes at %p, leaving Linux\n",
	    STAGE, tp_id(), plen, ubuf + klen + tlen);

	smp_call_function(park_other, 0, 0);	/* do not wait: it never returns */
	{
		/* Wait for the other thread to report parked (~1 s budget). */
		unsigned long n;

		for (n = 0; n < 100000000ul && !parked; n++)
			continue;
		if (!parked) {
			uputs("spboot: other thread did not park, staying in Linux\n");
			return -16;	/* -EBUSY; TP1 may still park later */
		}
	}
	irq_off();
	uputs("spboot: TP1 parked, TP0 leaving Linux\n");
	tramp = (void *)(ubuf + klen);
#if STAGE == 2
	tramp(0, 0, 0, (unsigned long)(ubuf + klen + tlen));
#else
	tramp(LOAD_ADDR, (unsigned long)(ubuf + klen + tlen), plen, ENTRY_ADDR);
#endif
	for (;;)
		continue;
#endif
}

void
cleanup_module(void)
{
}

/* Module metadata, laid out to match the stock 3.4 kernel's struct module. */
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
	.name = "spboot",
	.init = init_module,
	.exit = cleanup_module,
};

static const char mi_license[]
    __attribute__((section(".modinfo"), used, aligned(1))) = "license=GPL";
static const char mi_vermagic[]
    __attribute__((section(".modinfo"), used, aligned(1))) =
    "vermagic=3.4.11-rt19 SMP preempt mod_unload MIPS32_R1 32BIT ";

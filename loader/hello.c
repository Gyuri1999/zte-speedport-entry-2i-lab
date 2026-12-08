/*
 * Bare-metal C test for the BCM63381, linked to run uncached at LOAD_BASE.
 * Proves: C from the NetBSD cross compiler runs, the stack works, and the
 * CPU Count register ticks (the clock NetBSD will use, MIPS timer IRQ 7).
 */
#define UART0		0xb0000280ul
#define REG(o)		(*(volatile unsigned int *)(UART0 + (o)))

static void
putc(int c)
{
	while (((REG(0x08) >> 24) & 0x1f) >= 14)
		continue;
	REG(0x14) = (unsigned int)c & 0xff;
}

static void
puts(const char *s)
{
	for (; *s; s++) {
		if (*s == '\n')
			putc('\r');
		putc(*s);
	}
}

static void
puthex(unsigned int v)
{
	int i;

	for (i = 28; i >= 0; i -= 4)
		putc("0123456789abcdef"[(v >> i) & 0xf]);
}

static unsigned int
count(void)
{
	unsigned int v;

	__asm__ volatile("mfc0 %0, $9" : "=r"(v));
	return v;
}

static unsigned int
prid(void)
{
	unsigned int v;

	__asm__ volatile("mfc0 %0, $15" : "=r"(v));
	return v;
}

void
hello_main(void)
{
	unsigned int c0, c1, n = 0;

	puts("\nspboot s3: C on BCM63381, PRId=");
	puthex(prid());
	puts("\n");
	for (;;) {
		c0 = count();
		/* busy loop, then report how far Count moved */
		for (volatile unsigned int i = 0; i < 1000000; i++)
			continue;
		c1 = count();
		puts("tick ");
		puthex(n++);
		puts(" count delta ");
		puthex(c1 - c0);
		puts("\n");
	}
}

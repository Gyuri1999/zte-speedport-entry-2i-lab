/*
 * spboot1 entry.  The image is linked at RELOC but may be started at any
 * address (CFE and spkboot both put it at 0x80010000): this part is
 * position independent, copies the whole image (code + payload) to RELOC,
 * flushes the caches and continues there.
 *
 * Caches: 32 KB data, 64 KB instruction, 16-byte lines (as spkboot.c).
 */
	.set	noreorder
	.set	mips32
	.section .start, "ax"
	.globl	_start
_start:
	b	1f
	 nop
	.word	0x53504231		/* "SPB1" */
	.word	0			/* +12: image length, set by mkimage */
1:	mfc0	$t0, $12
	li	$t1, ~1
	and	$t0, $t0, $t1
	mtc0	$t0, $12		/* interrupts off */
	bal	2f
	 nop
2:	addiu	$t0, $ra, -(2b - _start)	/* where we are */
	lui	$t2, %hi(_start)
	addiu	$t2, $t2, %lo(_start)		/* where we belong */
	beq	$t0, $t2, 4f
	 lw	$t1, 12($t0)
	addu	$t1, $t1, $t0
3:	lw	$t3, 0($t0)
	addiu	$t0, $t0, 4
	sw	$t3, 0($t2)
	sltu	$t4, $t0, $t1
	bnez	$t4, 3b
	 addiu	$t2, $t2, 4
4:	lui	$t0, 0x8000
	lui	$t1, 0x8000
	ori	$t1, $t1, 0x8000
5:	cache	0x01, 0($t0)		/* write back + invalidate D */
	addiu	$t0, $t0, 16
	bne	$t0, $t1, 5b
	 nop
	sync
	lui	$t9, %hi(reloc)
	addiu	$t9, $t9, %lo(reloc)
	lui	$t0, 0x2000
	or	$t9, $t9, $t0		/* uncached alias of the copy */
	jr	$t9
	 nop

reloc:	lui	$t0, 0x8000
	lui	$t1, 0x8001
6:	cache	0x00, 0($t0)		/* invalidate I */
	addiu	$t0, $t0, 16
	bne	$t0, $t1, 6b
	 nop
	sync
	lui	$sp, %hi(_stack)
	addiu	$sp, $sp, %lo(_stack)
	lui	$t9, %hi(main)
	addiu	$t9, $t9, %lo(main)
	jr	$t9
	 nop

/* void jump_to(entry, arg): flush both caches, enter with arg in a0 */
	.globl	jump_to
jump_to:
	move	$t8, $a0
	move	$t7, $a1
	lui	$t0, 0x8000
	lui	$t1, 0x8000
	ori	$t1, $t1, 0x8000
7:	cache	0x01, 0($t0)
	addiu	$t0, $t0, 16
	bne	$t0, $t1, 7b
	 nop
	sync
	lui	$t9, %hi(8f)
	addiu	$t9, $t9, %lo(8f)
	lui	$t0, 0x2000
	or	$t9, $t9, $t0
	jr	$t9
	 nop
8:	lui	$t0, 0x8000
	lui	$t1, 0x8001
9:	cache	0x00, 0($t0)
	addiu	$t0, $t0, 16
	bne	$t0, $t1, 9b
	 nop
	sync
	move	$a0, $t7
	move	$a1, $zero
	move	$a2, $zero
	move	$a3, $zero
	jr	$t8
	 nop

	.globl	read_count
read_count:
	jr	$ra
	 mfc0	$v0, $9

/* CP0 readers for the diagnostics */
	.macro	C0READ name, reg, sel
	.globl	\name
\name:	jr	$ra
	 mfc0	$v0, $\reg, \sel
	.endm
	C0READ	c0_status, 12, 0
	C0READ	c0_cause, 13, 0
	C0READ	c0_epc, 14, 0
	C0READ	c0_prid, 15, 0
	C0READ	c0_config, 16, 0
	C0READ	c0_config1, 16, 1
	C0READ	c0_compare, 11, 0
	C0READ	c0_index, 0, 0
	C0READ	c0_random, 1, 0
	C0READ	c0_context, 4, 0
	C0READ	c0_pagemask, 5, 0
	C0READ	c0_wired, 6, 0
	C0READ	c0_entryhi, 10, 0
	C0READ	c0_brcm0, 22, 0
	C0READ	c0_brcm1, 22, 1
	C0READ	c0_brcm2, 22, 2
	C0READ	c0_brcm3, 22, 3
	C0READ	c0_brcm6, 22, 6

	.globl	c0_set_status
c0_set_status:
	mtc0	$a0, $12
	sll	$zero, $zero, 3		/* ehb */
	jr	$ra
	 nop

/* void flush_caches(void): write back D, invalidate I (run uncached) */
	.globl	flush_caches
flush_caches:
	lui	$t0, 0x8000
	lui	$t1, 0x8000
	ori	$t1, $t1, 0x8000
1:	cache	0x01, 0($t0)
	addiu	$t0, $t0, 16
	bne	$t0, $t1, 1b
	 nop
	sync
	lui	$t9, %hi(2f)
	addiu	$t9, $t9, %lo(2f)
	lui	$t0, 0x2000
	or	$t9, $t9, $t0
	jr	$t9
	 nop
2:	lui	$t0, 0x8000
	lui	$t1, 0x8001
3:	cache	0x00, 0($t0)
	addiu	$t0, $t0, 16
	bne	$t0, $t1, 3b
	 nop
	sync
	jr	$ra
	 nop

/*
 * Exception self-test.  vec_stub is copied to the vectors; it jumps to
 * exc_handler with the vector number in k1.  The handler notes what
 * happened, steps over the faulting instruction and returns.
 */
	.globl	vec_stub, vec_stub_end
vec_stub:
	lui	$k0, %hi(exc_handler)
	addiu	$k0, $k0, %lo(exc_handler)
	jr	$k0
	 li	$k1, 0			/* patched: vector number */
vec_stub_end:

exc_handler:
	lui	$k0, %hi(exc_seen)
	addiu	$k0, $k0, %lo(exc_seen)
	sw	$k1, 4($k0)		/* vector */
	mfc0	$k1, $13
	sw	$k1, 8($k0)		/* cause */
	mfc0	$k1, $14
	sw	$k1, 12($k0)		/* epc */
	addiu	$k1, $k1, 4
	mtc0	$k1, $14
	lw	$k1, 0($k0)
	addiu	$k1, $k1, 1
	sw	$k1, 0($k0)		/* count */
	sll	$zero, $zero, 3
	.set	mips32
	eret
	 nop

	.globl	do_break, do_tlbmiss
do_break:
	break
	jr	$ra
	 nop
do_tlbmiss:
	lui	$t0, 0xc000
	lw	$t1, 0($t0)		/* no TLB entry: refill exception */
	jr	$ra
	 nop

/* writers used to put the CPU into the state CFE leaves (test builds) */
	.globl	c0_set_compare, c0_set_brcm2, tlb_clear_all
c0_set_compare:
	mtc0	$a0, $11
	jr	$ra
	 sll	$zero, $zero, 3
c0_set_brcm2:
	mtc0	$a0, $22, 2
	jr	$ra
	 sll	$zero, $zero, 3
/* every TLB entry invalid, each with its own unmapped address */
tlb_clear_all:
	mtc0	$zero, $2		/* EntryLo0 */
	mtc0	$zero, $3		/* EntryLo1 */
	mtc0	$zero, $5		/* PageMask */
	mtc0	$zero, $6		/* Wired */
	li	$t0, 0
	lui	$t1, 0x8000
1:	mtc0	$t0, $0			/* Index */
	mtc0	$t1, $10		/* EntryHi */
	sll	$zero, $zero, 3
	tlbwi
	addiu	$t0, $t0, 1
	addiu	$t1, $t1, 0x2000
	sltiu	$t2, $t0, 32
	bnez	$t2, 1b
	 nop
	mtc0	$zero, $10
	jr	$ra
	 sll	$zero, $zero, 3

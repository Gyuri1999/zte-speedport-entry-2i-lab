/*
 * Position-independent bare-metal test for the BCM63381: print a line on
 * UART0 and spin.  Runs wherever spboot stage 2 leaves it.  Uses only
 * registers, no stack, no data section.
 */
	.set	noreorder
	.set	mips32
	.text
	.globl	_start
_start:
	lui	$t0, 0xb000
	ori	$t0, $t0, 0x0280	/* UART0 */
	bal	1f			/* $ra = address of msg */
	nop
msg:	.asciz	"\r\nspboot s2: bare metal on BCM63381, Linux is gone\r\n"
	.balign	4
1:	move	$t1, $ra
2:	lbu	$t2, 0($t1)
	beqz	$t2, 4f
	nop
3:	lw	$t3, 0x08($t0)		/* MCTL: TX fill level in 24..28 */
	srl	$t3, $t3, 24
	andi	$t3, $t3, 0x1f
	sltiu	$t3, $t3, 14
	beqz	$t3, 3b
	nop
	sw	$t2, 0x14($t0)		/* FIFO */
	b	2b
	addiu	$t1, $t1, 1
4:	b	4b
	nop

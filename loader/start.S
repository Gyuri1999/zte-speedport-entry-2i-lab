/* Entry for hello.c: set up a stack below the image, clear bss, call C. */
	.set	noreorder
	.set	mips32
	.text
	.globl	_start
_start:
	la	$sp, _start
	addiu	$sp, $sp, -32
	la	$t0, __bss_start
	la	$t1, _end
1:	beq	$t0, $t1, 2f
	nop
	sw	$zero, 0($t0)
	b	1b
	addiu	$t0, $t0, 4
2:	la	$t9, hello_main
	jalr	$t9
	nop
3:	b	3b
	nop

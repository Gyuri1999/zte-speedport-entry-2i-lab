OUTPUT_ARCH(mips)
ENTRY(_start)
SECTIONS
{
	. = LOAD_BASE;
	.text : { *(.text.start) *(.text*) }
	.rodata : { *(.rodata*) }
	.data : { *(.data*) *(.sdata*) }
	__bss_start = .;
	.bss : { *(.sbss*) *(.bss*) *(COMMON) }
	. = ALIGN(4);
	_end = .;
	/DISCARD/ : { *(.reginfo) *(.MIPS.abiflags) *(.pdr) *(.comment) *(.gnu.attributes) }
}

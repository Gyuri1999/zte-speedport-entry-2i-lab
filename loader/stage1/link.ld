/* spboot1: code and payload at RELOC, work memory 8 MB above it. */
OUTPUT_ARCH(mips)
ENTRY(_start)
SECTIONS
{
	. = 0x81000000;
	.text : { *(.start) *(.text .text.*) *(.rodata .rodata.*) *(.data .data.*) }
	. = ALIGN(16);
	_payload = .;
	. = 0x81800000;
	.bss (NOLOAD) : { __bss_start = .; *(.bss .bss.* .sbss .scommon COMMON) . = ALIGN(4); __bss_end = .; }
	. = 0x81900000;
	_stack = . - 32;
	/DISCARD/ : { *(.reginfo) *(.MIPS.abiflags) *(.pdr) *(.comment) *(.gnu.attributes) *(.eh_frame) }
}

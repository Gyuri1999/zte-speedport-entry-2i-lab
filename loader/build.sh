#!/bin/sh
# Build the three Speedport bring-up modules into ./tftp.
#   spboot1.ko  stage 1: printk + direct UART write, returns (checks module format)
#   spboot2.ko  stage 2: parks TP1, leaves Linux, runs hello_asm in place
#   spboot3.ko  stage 3: parks TP1, copies hello.c build to 0xa0010000, runs it
# usage: TOOLS=/Volumes/nbsd63381/tools/bin sh build.sh
set -eu
cd "$(dirname "$0")"
: "${TOOLS:?set TOOLS to the bin directory of the NetBSD cross tools}"
X=$TOOLS/mipseb--netbsd-
BASE="-EB -march=mips32 -msoft-float -G 0 -fno-pic -mno-abicalls -ffreestanding \
 -fno-tree-loop-distribute-patterns -fno-asynchronous-unwind-tables -Os -Wall -Wextra"
mkdir -p tftp obj

# Assembly test: position independent.
${X}gcc $BASE -c -o obj/hello_asm.o hello_asm.S
${X}ld -EB -Ttext 0x80000000 -e _start -o obj/hello_asm.elf obj/hello_asm.o
${X}objcopy -O binary -j .text obj/hello_asm.elf obj/hello_asm.bin

# C test linked to run uncached at 0xa0010000 (where a NetBSD kernel will go).
${X}gcc $BASE -c -o obj/start.o start.S
${X}gcc $BASE -c -o obj/hello.o hello.c
${X}ld -EB -nostdlib -static -T hello.ld --defsym LOAD_BASE=0xa0010000 \
    -o obj/hello_k1.elf obj/start.o obj/hello.o
${X}objcopy -O binary obj/hello_k1.elf obj/hello_k1.bin

KF="$BASE -mlong-calls"
${X}gcc $KF -DSTAGE=1 -c -o tftp/spboot1.ko spboot.c
${X}gcc $KF -DSTAGE=2 -DPAYLOAD='"obj/hello_asm.bin"' -c -o tftp/spboot2.ko spboot.c
${X}gcc $KF -DSTAGE=3 -DPAYLOAD='"obj/hello_k1.bin"' \
    -DLOAD_ADDR=0xa0010000ul -c -o tftp/spboot3.ko spboot.c

# Sanity: vermagic present, struct module section is exactly 0x13c bytes.
for m in tftp/spboot1.ko tftp/spboot2.ko tftp/spboot3.ko; do
	${X}readelf -p .modinfo "$m" | grep -q 'vermagic=3.4.11-rt19 SMP preempt mod_unload MIPS32_R1 32BIT' \
	    || { echo "ERROR: $m vermagic" >&2; exit 1; }
	sz=$(${X}readelf -S -W "$m" | awk '$2 == ".gnu.linkonce.this_module" { print $6 }')
	[ "$sz" = "00013c" ] || { echo "ERROR: $m this_module size $sz" >&2; exit 1; }
done
ls -l tftp/*.ko
echo "ok"

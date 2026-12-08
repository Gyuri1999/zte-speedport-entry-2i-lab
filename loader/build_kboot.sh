#!/bin/sh
# Wrap a NetBSD kernel into tftp/spkboot.ko.
# usage: TOOLS=/Volumes/nbsd63381/tools/bin sh build_kboot.sh path/to/netbsd
set -eu
cd "$(dirname "$0")"
: "${TOOLS:?set TOOLS to the bin directory of the NetBSD cross tools}"
X=$TOOLS/mipseb--netbsd-
KERNEL=${1:?usage: build_kboot.sh path/to/netbsd}
mkdir -p tftp obj

LOAD=0x$(${X}readelf -l -W "$KERNEL" | awk '$1 == "LOAD" { print substr($3, 3); exit }')
ENTRY=$(${X}readelf -h "$KERNEL" | awk '/Entry point/ { print $4 }')
END=0x$(${X}nm "$KERNEL" | awk '$3 == "end" { print $1 }')
${X}objcopy -O binary "$KERNEL" obj/netbsd.bin
SIZE=$(wc -c < obj/netbsd.bin | tr -d ' ')
echo "kernel: load $LOAD entry $ENTRY end $END flat $SIZE bytes"

# A flat image of 12,563,472 bytes froze in the loader twice ('X': the copy
# did not verify); 12,373,820 and below have always worked.  Something in
# the stock firmware keeps writing above that.  Keep the image small.
[ "$SIZE" -le 12400000 ] || { echo "ERROR: kernel image $SIZE bytes is over 12400000; the loader copy fails (CX)" >&2; exit 1; }

# Kernel (with bss) must end below the TP1 park page.
python3 -I -c "import sys; end=int('$END',16)&0x1fffffff; sys.exit(0 if end < 0x07ecd000 else 1)"

${X}gcc -EB -march=mips32 -msoft-float -G 0 -fno-pic -mno-abicalls \
    -ffreestanding -fno-tree-loop-distribute-patterns \
    -fno-asynchronous-unwind-tables -mlong-calls -Os -Wall -Wextra \
    -DLOAD_ADDR=${LOAD}ul -DENTRY_ADDR=${ENTRY}ul -DPAYLOAD='"obj/netbsd.bin"' \
    -c -o tftp/spkboot.ko spkboot.c

${X}readelf -p .modinfo tftp/spkboot.ko | grep -q 'vermagic=3.4.11-rt19 SMP preempt mod_unload MIPS32_R1 32BIT'
sz=$(${X}readelf -S -W tftp/spkboot.ko | awk '$2 == ".gnu.linkonce.this_module" { print $6 }')
[ "$sz" = "00013c" ] || { echo "ERROR: this_module size $sz" >&2; exit 1; }
echo "imports: $(${X}nm -u tftp/spkboot.ko | awk '{print $2}' | tr '\n' ' ')"
ls -l tftp/spkboot.ko

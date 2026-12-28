#!/bin/sh
# Build spboot1 with a NetBSD kernel behind it.
#
#   TOOLS=/Volumes/nbsd63381/tools/bin sh build.sh path/to/netbsd [test|flash]
#
# test  (default): the "stock" word erases scratch block 959 of the test
#        window and the kernel is started anyway.  The result is also
#        wrapped in ../obj/spkboot-stage1.ko so that it can be started
#        from the stock Linux like any NetBSD test boot (no flash write
#        other than that scratch block, and only on request).
# flash: the "stock" word erases block 425, the slot 1 version head.
#        Only obj/spboot1-flash.img is made; nothing here writes it.
set -eu
cd "$(dirname "$0")"
: "${TOOLS:?set TOOLS to the bin directory of the NetBSD cross tools}"
X=$TOOLS/mipseb--netbsd-
KERNEL=${1:?usage: build.sh path/to/netbsd [test|flash]}
MODE=${2:-test}
case $MODE in
# EMULATE=1 in the environment: the test build also puts the CPU and the
# flash controller into the state CFE leaves before it starts the kernel.
test)	DEFS="-DERASE_BLOCK=959 -DAFTER_ERASE_CONTINUE -DTEST_PROTECT -DWAIT_SECS=2 ${EMULATE:+-DEMULATE_CFE}" ;;
flash)	DEFS="-DERASE_BLOCK=425 -DMONITOR -DWAIT_SECS=3" ;;
# no kernel: erase and reset at once.  reverttest uses scratch block 959
# and is wrapped for a start from RAM; revert uses the slot 1 head (425)
# and is what test image A carries.
reverttest) DEFS="-DERASE_BLOCK=959 -DAUTO_REVERT -DMONITOR -DTEST_PROTECT -DWAIT_SECS=0" ;;
revert)	DEFS="-DERASE_BLOCK=425 -DAUTO_REVERT -DMONITOR -DWAIT_SECS=0" ;;
*)	echo "mode: test, flash, reverttest or revert" >&2; exit 1 ;;
esac
O=../obj
mkdir -p $O

LOAD=$(${X}readelf -l -W "$KERNEL" | awk '$1 == "LOAD" { print substr($3, 3); exit }')
ENTRY=$(${X}readelf -h "$KERNEL" | awk '/Entry point/ { print substr($4, 3) }')
${X}objcopy -O binary "$KERNEL" $O/stage1-kernel.bin

CFLAGS="-EB -march=mips32 -msoft-float -G 0 -fno-pic -mno-abicalls
    -ffreestanding -fno-builtin -fno-tree-loop-distribute-patterns
    -fno-asynchronous-unwind-tables -O2 -Wall -Wextra"
BUILD="$MODE $(date +%Y-%m-%d\ %H:%M)"
${X}gcc $CFLAGS $DEFS -DBUILD="\"$BUILD\"" -c -o $O/s1_main.o main.c
${X}gcc $CFLAGS -c -o $O/s1_lzma.o lzma.c
${X}gcc $CFLAGS -c -o $O/s1_bootlog.o bootlog.c
${X}gcc $CFLAGS -c -o $O/s1_start.o start.S
${X}ld -EB -T link.ld -o $O/spboot1-$MODE.elf $O/s1_start.o $O/s1_main.o $O/s1_lzma.o $O/s1_bootlog.o
${X}objcopy -O binary -j .text $O/spboot1-$MODE.elf $O/spboot1-$MODE.bin
# pad to the payload address
python3 -I -c "
import sys
p=sys.argv[1]; d=open(p,'rb').read(); d+=b'\0'*(-len(d)%16); open(p,'wb').write(d)" $O/spboot1-$MODE.bin
PAY=$(${X}nm $O/spboot1-$MODE.elf | awk '$3 == "_payload" { print $1 }')
SZ=$(wc -c < $O/spboot1-$MODE.bin | tr -d ' ')
python3 -I -c "import sys; sys.exit(0 if int('$PAY',16) == 0x81000000 + $SZ else 1)" ||
    { echo "ERROR: payload symbol $PAY does not follow the code ($SZ bytes)" >&2; exit 1; }
case $MODE in
revert*) python3 -I -c "
import struct, sys
d = bytearray(open(sys.argv[1], 'rb').read())
assert d[8:12] == b'SPB1'
d[12:16] = struct.pack('>I', len(d))
open(sys.argv[2], 'wb').write(d)" $O/spboot1-$MODE.bin $O/spboot1-$MODE.img ;;
*) python3 -I mkimage.py $O/spboot1-$MODE.bin $O/stage1-kernel.bin $LOAD $ENTRY $O/spboot1-$MODE.img ;;
esac

case $MODE in
test|reverttest) ;;
*) ls -l $O/spboot1-$MODE.img; exit 0 ;;
esac
cd ..
[ $MODE = test ] || { ${X}gcc -EB -march=mips32 -msoft-float -G 0 -fno-pic -mno-abicalls \
    -ffreestanding -fno-tree-loop-distribute-patterns \
    -fno-asynchronous-unwind-tables -mlong-calls -Os -Wall -Wextra \
    -DLOAD_ADDR=0x80010000ul -DENTRY_ADDR=0x80010000ul \
    -DPAYLOAD='"obj/spboot1-reverttest.img"' -c -o obj/spkboot-reverttest.ko spkboot.c
    ls -l obj/spboot1-reverttest.img obj/spkboot-reverttest.ko; exit 0; }
${X}gcc -EB -march=mips32 -msoft-float -G 0 -fno-pic -mno-abicalls \
    -ffreestanding -fno-tree-loop-distribute-patterns \
    -fno-asynchronous-unwind-tables -mlong-calls -Os -Wall -Wextra \
    -DLOAD_ADDR=0x80010000ul -DENTRY_ADDR=0x80010000ul \
    -DPAYLOAD='"obj/spboot1-test.img"' -c -o obj/spkboot-stage1.ko spkboot.c
ls -l obj/spboot1-test.img obj/spkboot-stage1.ko

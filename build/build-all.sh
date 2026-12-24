#!/bin/sh
# Build NetBSD for the Speedport Entry 2i from nothing: toolchain, the
# libraries and headers, kernel, memory disk, and the loader module.
#
#   WORK=./nb sh build/build-all.sh
#
# Environment (defaults in brackets):
#   WORK      build directory [./nb]; needs a case-sensitive file system
#   STEPS     which parts to run [src tools dist kernel ramdisk loader]
#   FORK_URL  NetBSD fork [https://github.com/Gyuri1999/src.git]
#   BRANCH    branch with the port [speedport-bcm63381]
#   JOBS      parallel jobs [number of CPUs]
#   BNWFWDIR  directory with the Wi-Fi firmware files (docs/building.md);
#             without it the image is built without Wi-Fi firmware
#
# Results: $WORK/out/netbsd.md (kernel with its root file system) and
# loader/tftp/spkboot.ko (the same, started from the stock Linux).
# Nothing here talks to the router.
set -eu

REPO=$(cd "$(dirname "$0")/.." && pwd)
WORK=${WORK:-./nb}
STEPS=${STEPS:-src tools dist kernel ramdisk loader}
FORK_URL=${FORK_URL:-https://github.com/Gyuri1999/src.git}
BRANCH=${BRANCH:-speedport-bcm63381}
JOBS=${JOBS:-$(getconf _NPROCESSORS_ONLN)}
CONF=BCM63381_MD

mkdir -p "$WORK/out"
WORK=$(cd "$WORK" && pwd)
SRC=$WORK/src OBJ=$WORK/obj TOOLS=$WORK/tools
B=$OBJ/sys/arch/evbmips/compile/$CONF
RD=$OBJ/distrib/evbmips/bcm63381ramdisk
BNWFWDIR=${BNWFWDIR:-$WORK/bnw-firmware}
export PATH="$TOOLS/bin:$PATH"

# NetBSD needs names that differ only in case.
: > "$WORK/.CaseTest"
[ ! -e "$WORK/.casetest" ] || { rm -f "$WORK/.CaseTest"
    echo "ERROR: $WORK is not case-sensitive (docs/building.md)" >&2; exit 1; }
rm -f "$WORK/.CaseTest"

# run LOG CMD...: keep the output in a file, show the end when it fails
run() {
	log=$WORK/out/$1.log; shift
	"$@" > "$log" 2>&1 || { tail -30 "$log" >&2
	    echo "ERROR: failed, see $log" >&2; exit 1; }
}

step_src() {
	[ -d "$SRC/.git" ] || git clone --depth 1 -b "$BRANCH" "$FORK_URL" "$SRC"
}

step_tools() {
	cd "$SRC"
	run tools ./build.sh -U -u -j"$JOBS" -m evbmips-eb \
	    -O "$OBJ" -T "$TOOLS" tools
}

step_dist() {
	cd "$SRC"
	run dist ./build.sh -U -u -j"$JOBS" -m evbmips-eb \
	    -O "$OBJ" -T "$TOOLS" \
	    -V MKCXX=no -V MKMAN=no -V MKDOC=no -V MKINFO=no -V MKHTML=no \
	    -V MKNLS=no -V MKKERBEROS=no -V MKLDAP=no -V MKPAM=no -V MKYP=no \
	    -V MKLLVM=no -V MKX11=no -V MKGDB=no -V MKGCCCMDS=no \
	    -V MKBINUTILS=no -V MKRUMP=no -V MKCOMPAT=no distribution
}

step_kernel() {
	cd "$SRC/sys/arch/evbmips/conf"
	run config nbconfig -b "$B" -s "$SRC/sys" "$CONF"
	cd "$B"
	run depend nbmake-evbmips-eb depend
	run kernel nbmake-evbmips-eb -j"$JOBS"
}

step_ramdisk() {
	[ -f "$BNWFWDIR/ucode30_mimo.fw" ] ||
	    echo "note: no Wi-Fi firmware in $BNWFWDIR, the image is without it"
	cd "$SRC/distrib/evbmips/bcm63381ramdisk"
	run ramdisk-obj nbmake-evbmips-eb obj
	run ramdisk nbmake-evbmips-eb BNWFWDIR="$BNWFWDIR"
}

step_loader() {
	cp "$B/netbsd" "$WORK/out/netbsd.md"
	mipseb--netbsd-mdsetimage "$WORK/out/netbsd.md" "$RD/ramdisk.fs"
	TOOLS=$TOOLS/bin sh "$REPO/loader/build_kboot.sh" "$WORK/out/netbsd.md"
}

for s in $STEPS; do
	case $s in
	src|tools|dist|kernel|ramdisk|loader) ;;
	*) echo "unknown step: $s" >&2; exit 1 ;;
	esac
	echo "== $s"
	step_$s
done

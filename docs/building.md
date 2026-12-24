# Building

The script [`build/build-all.sh`](../build/build-all.sh) does all of it.
[`build/README.md`](../build/README.md) has its options.

## What you need

- About 15 GB of disk on a **case-sensitive** file system.
- On Linux: `build-essential`, `git`, `zlib1g-dev`. On macOS: the Xcode
  command line tools and a case-sensitive volume:

```sh
hdiutil create -size 40g -type SPARSE -fs "Case-sensitive APFS" -volname nbsd63381 nbsd63381.sparseimage
hdiutil attach nbsd63381.sparseimage
WORK=/Volumes/nbsd63381 sh build/build-all.sh
```

## Wi-Fi firmware

The Wi-Fi chip needs microcode that may not be redistributed, so neither this
repository nor the fork has it. Without it everything builds and runs except
Wi-Fi. Four files go in one directory, given to the script as `BNWFWDIR`:

| File | From |
|---|---|
| `ucode30_mimo.fw`, `n16initvals30.fw`, `n16bsinitvals30.fw` | Broadcom's `broadcom-wl-6.30.163.46`, cut with `b43-fwcutter` 019 |
| `sprom.bin` | built by `tools/mk_bnw_sprom.py` from dumps of your own router |

```sh
b43-fwcutter -w out broadcom-wl-6.30.163.46.wl_apsta.o
```

An image that contains these files must not be published.

## Results

| File | |
|---|---|
| `$WORK/out/netbsd.md` | kernel with its root file system |
| `loader/tftp/spkboot.ko` | the same, to start from the stock Linux |

## A slot image

`mkslot.py` needs a full backup of your own flash as a template. It rebuilds
both stock heads bit for bit first, then runs a model of CFE's checks on the
result. The packer needs liblzma on the host.

```sh
export TOOLS=$WORK/tools/bin
cc -O2 -o loader/obj/lzma1enc loader/stage1/lzma1enc.c -llzma
sh loader/stage1/build.sh $WORK/out/netbsd.md flash
python3 loader/stage1/mkslot.py build FLASH-BACKUP loader/obj/lzma1enc \
    loader/obj/spboot1-flash.img OUTDIR
```

It must end with `ALL CHECKS PASSED`. `OUTDIR` then holds `kernel.bin` (blocks
288–311) and `head.bin` (block 425). They contain parts of the stock firmware:
do not publish them.

## Only the web page

```sh
python3 tools/dashboard_mock.py $WORK/src/distrib/evbmips/bcm63381ramdisk/spwebd.html
```

serves the page with sample data on `http://127.0.0.1:8899/`.

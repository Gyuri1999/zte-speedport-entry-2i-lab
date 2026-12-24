# Build

[`build-all.sh`](build-all.sh) clones the NetBSD fork
([`Gyuri1999/src` @ `speedport-bcm63381`](https://github.com/Gyuri1999/src/tree/speedport-bcm63381)),
builds the cross toolchain, the libraries, the `BCM63381_MD` kernel, the
memory disk, and `loader/tftp/spkboot.ko`.

```sh
WORK=/path/to/case-sensitive/dir sh build/build-all.sh
```

| Variable | Default | |
|---|---|---|
| `WORK` | `./nb` | build directory, case-sensitive |
| `STEPS` | `src tools dist kernel ramdisk loader` | run only some of them; `update` is extra |
| `BNWFWDIR` | `$WORK/bnw-firmware` | Wi-Fi firmware ([building.md](../docs/building.md)) |
| `JOBS` | number of CPUs | |
| `FORK_URL`, `BRANCH` | the fork above | |

After a change in the kernel only:

```sh
WORK=... STEPS="kernel loader" sh build/build-all.sh
```

The update file for the web interface, `$WORK/out/speedport-N.spfw`
([installing.md](../docs/installing.md#updating)); needs `xz`'s liblzma:

```sh
WORK=... STEPS="kernel ramdisk loader update" sh build/build-all.sh
```

Every kernel step gives the next build number N.

Logs are in `$WORK/out/`.

With Docker:

```sh
docker build -t speedport-build build/
docker run --rm -v speedport-nb:/work -v "$PWD:/repo" speedport-build
```

`.github/workflows/build.yml` runs the same script on GitHub. It starts only
by hand (Actions → build → Run workflow), because a private repository pays
for its minutes. Its image has no Wi-Fi firmware.

## What has been tested

The `kernel`, `ramdisk` and `loader` steps were run with this script on
macOS. The `tools` and `dist` commands are the ones the toolchain in use was
built with, but the script has not yet been run from an empty directory, in
Docker, or on GitHub.

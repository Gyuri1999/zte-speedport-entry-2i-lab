# NetBSD mapping checklist — Speedport Entry 2i

Goal: collect the remaining facts needed for a minimal NetBSD bring-up on the BCM63381B0. The first milestone is a kernel that starts from RAM/TFTP and prints on the serial console. Ethernet and storage come later.

## Known baseline

- BCM63381B0, BMIPS4350 V8.1, MIPS32 big-endian, 600 MHz; 128 MiB RAM.
- CFE 1.0.38-116.118, two firmware slots; no autoboot-interrupt prompt seen. Its exact boot partition contains a host/TFTP run option, but the live command prompt has not been inspected.
- Linux 3.4.11-rt19; UART ttyS0 at physical `0x10000280`, IRQ 8; ttyS1 at `0x100002a0`, IRQ 9.
- W25N01GV SPI NAND (128 MiB); `/proc/mtd` names are recorded in `hardware-map.md`.
- Serial TX was verified by writing one byte to the known UART FIFO register. Do not repeat register writes during mapping.

## Rules for this phase

- Read-only inspection only. Do not write to `/dev/mtd*`, `/dev/mem`, CFE environment, or flash utilities. The active rootfs and CFE partitions have already been copied through read-only `/dev/mtdblock*` devices; do not copy configuration partitions.
- Do not change boot slot, boot flags, or router configuration.
- Keep captures private: process lists and configuration listings can reveal credentials or network details. Do not copy `/usercfg`, `/backcfg`, `/env`, or decrypted configuration into this folder.
- Run commands on the router's existing telnet shell, one short line at a time. Send only the specific `/proc` files listed below to the bench TFTP server; inspect them locally before adding sanitized results to the map.

## 1. Capture runtime platform facts

On the Mac, start the existing bench TFTP server:

```sh
python3 tools/bench_tftpd.py 192.168.1.2 6969 /tmp/speedport-tftp
```

On the router, inspect the following (each command separately):

```sh
cat /proc/cmdline
cat /proc/meminfo
cat /proc/mtd
cat /proc/iomem
cat /proc/interrupts
cat /proc/timer_list
cat /proc/cpuinfo
cat /proc/tty/drivers
cat /proc/modules
```

If a file is absent, note that and continue. For available files, upload one at a time (example shown for `cmdline`):

```sh
tftp -p -l /proc/cmdline -r cmdline.txt 192.168.1.2 6969
```

Repeat with a distinct remote name for each file. The server places uploads in `/tmp/speedport-tftp/in/`. Review for secrets before sharing or committing. Do not upload `/proc/kallsyms` again; the current copy is already saved.

Also collect console output from a normal reboot and save it as a new dated serial capture. Do not interrupt power mid-boot. This will help correlate the kernel's RAM map, interrupt setup, NAND geometry and device registrations.

## 2. Map the board's I/O without touching hardware registers

From the serial boot log and the read-only `/proc` captures, record:

- RAM start/end and any reserved regions.
- interrupt controller identity and IRQ assignments for UART, Ethernet, DSL, USB and Wi-Fi.
- timer source, frequency and clockevent setup.
- UART register layout, clock, baud divisor and receive behavior from the Linux driver/source. TX has already been proven; avoid probing registers with `sw`.
- Ethernet MAC, switch ports/PHY addresses, and which interfaces map to the physical jacks.
- NAND page/OOB/erase geometry and partition offsets, using boot logs and read-only metadata only.

The verified read-only extraction method is TFTP from `/dev/mtdblockN`; the active rootfs and boot partitions are already saved under `references/zte-runtime/`. Configuration partitions contain secrets and must not be copied.

## 3. Check the boot path safely

Use the serial log and read-only CFE image to document its image format, load addresses, command line and slot selection. The exact CFE binary contains `Run from flash/host/tftp (f/h/c)`, `h = tftpd from host`, a host-run filename (`vmlinux`), and a boot-delay setting whose `0` value means a persistent prompt. This proves a host/TFTP mode is present in this build. The live prompt and exact command/image expectations remain unverified; do not test guessed commands or change the CFE environment. At the next planned reboot, inspect only `help` and status output before considering any RAM load.

## 4. NetBSD source and build research

For the selected NetBSD source revision, inspect `evbmips` and existing Broadcom/MIPS machine support. Make a table of what can be reused and what must be written for this board:

- CPU / exception vectors / SMP and cache support.
- CFE handoff and kernel entry convention.
- BCM63381 interrupt controller and system timer.
- BCM63xx UART console.
- memory map and early boot memory allocator.
- minimal root filesystem and a safe way to load it (RAM disk or network).

Build an initial kernel with serial console and diagnostic output only. Do not target the router's NAND. Ethernet can be the second milestone; Wi-Fi, DSL, voice, USB and switch acceleration are out of scope until the kernel boots reliably.

## Results log

Append sanitized findings here, with source file and date for each fact. Mark each item `confirmed`, `inferred`, or `unknown`; do not place credentials or raw sensitive config here.

| Area | Status | Finding / source |
|---|---|---|
| Boot arguments and CFE handoff | partial | CFE selects slot 0, decompresses the kernel and jumps to `0x803976c0`; Linux reports `root=31:9 ro rootfstype=jffs2 irqaffinity=0`. The active slot's 12-byte kernel header and LZMA stream are decoded; the 5,105,152-byte raw MIPS kernel is preserved. Exact CFE strings prove a configurable host/TFTP run mode (`h = tftpd from host`), host-run name `vmlinux`, and `0=forever prompt`. Stored bootline uses `r=f`, router IP `192.168.1.254/24`, host IP `192.168.1.100`. Exact live command syntax and compatibility with a NetBSD image are not verified; inspect CFE `help`/status first. Details and hashes: `references/zte-runtime/README.md`. Sources: serial boot log, saved `/proc/cmdline`, `zte-rootfs1.bin`, and `zte-cfe-mtd0.bin` |
| RAM map / reserved memory | confirmed (Linux view) | CFE reports 128 MiB; Linux usable range is `0x00000000-0x07ecdfff` (length `0x07ece000`), with `0x132000` reserved for DSL. Sources: boot log and `iomem.txt` |
| Interrupt controller / IRQ map | partial | BCM63xx IRQs: timer 7, serial 8, DSL 16, WLAN 36, voice 92, OHCI 112, EHCI 113. Decoded exact kernel/driver code confirms RX DMA channels 0–3 use IRQs 23–26 respectively and the BCM63381 Ethernet driver registers IRQ57 (EPHY). IRQ23 and IRQ57 have runtime counts; TX IRQ behavior and other `brcm_*` lines 69/72/73 remain unknown. Captures and disassembly: `interrupts.txt`, `logs/kallsyms-3.4.11-rt19.txt`, `references/zte-runtime/README.md` |
| Timer / clockevent | partial | MIPS clock event on both CPUs; Linux config uses `CONFIG_MIPS_BCM963XX=y`; symbol `c0_compare_interrupt` and `/proc/interrupts` timer IRQ 7 strongly indicate the CPU Count/Compare timer. This is a supported inference; exact clock rate and NetBSD setup remain unverified. Sources: `timer-summary.txt`, kernel config, kallsyms |
| UART RX and interrupt operation | partial | RX and TX both work at 115200 8-N-1: one carriage return at Linux login produced `(none) login`; TX had been verified by known FIFO write. ttyS0 IRQ 8; symbols include `bcm63xx_int`, `bcm63xx_set_termios`, `bcm63xx_console_write`. Exact register/baud path and IRQ-driven operation still need source review. Sources: `logs/serial-uart-rx-2026-11-30.txt`, `tty-drivers.txt`, kernel config, kallsyms |
| Ethernet MAC / PHY / switch | partial | ZTE boot log identifies `eth0`–`eth3` as internal switch ports 0–3 with PHY IDs 1–4; `eth0` reached 100 Mbps full duplex and `bcm_enet` is loaded. `ethswctl -c switchinfo -v 0` reports UBUS connection, `Port Map=0xf`, `Phy Port Map=0xf`, Vendor ID `0x6300`, Device ID `0x63381`. Read-only `mibdump` calls sent counters to `dmesg`: switch MIB port 0 had about 50k TX/RX unicast packets; ports 1–3 showed zero in the captured snapshots. The physical jack used during these MIB snapshots was not recorded, so this does not yet map jacks to PHYs. The controlled move from physical LAN4 to LAN1 changed both `eth0` and `eth3` `/proc/net/dev` counters while `eth1`/`eth2` stayed unchanged, so those interface counters also do not establish jack mapping. Exact `bcm_enet.ko` and active `rootfs1` are preserved under `references/zte-runtime/`. The decoded kernel maps RX channel 0→IRQ23, channel 1→24, 2→25, 3→26. `bcm_enet.ko` registers IRQ57 on the BCM63381 path; the sibling header labels this EPHY. Runtime `/proc/interrupts` confirms activity on IRQ23 (2058) and IRQ57 (7), and zero on RX IRQ24–26. The TX DMA interrupt path remains undecoded; sibling header IDs 27–30 are only a reference until verified against the target. Physical LAN jack→switch/logical/PHY mapping remains unresolved. Exact disassembly notes and image hashes: `references/zte-runtime/README.md`. Sources: runtime kernel/module, CFE/boot capture, `switchinfo` and `mibdump` output, kernel config, `interrupts.txt`, LAN Status observations and `/proc/net/dev` captures (2026-11-30), sibling `63381_intr.h` |
| NAND geometry / partition offsets | confirmed (partition map) | Boot log gives offsets and ends; `/proc/mtd` confirms 128 KiB erase size. CFE reports 128 MiB NAND, 128 KiB blocks; page/OOB geometry remains unknown. Sources: boot log and `mtd.txt` |
| Safe RAM/TFTP boot path | partial | Exact CFE image confirms host/TFTP mode and a host-run filename, but the live prompt, exact invocation, and NetBSD image expectations remain unverified. No RAM image has been run. |
| NetBSD reusable machine support | partial | Official `evbmips` documentation lists no BCM63xx/BCM63381 board, though NetBSD publishes an `evbmips-mipseb` architecture. Generic MIPS code may be reusable, but startup and board drivers need source-level review. No local NetBSD source tree is present. [NetBSD/evbmips supported hardware](https://wiki.netbsd.org/ports/evbmips/) |

### CFE and NAND facts from the existing boot capture

The active slot is slot 0. CFE reports its image start at `0x00f00000`; slot 1 starts at `0x02400000`. For the active slot, CFE reports `start_block=120`, `kernel_magic_head=120`, `i=257`, `ver_blocks=137`, filesystem start `0x010a0000`, filesystem length `0x00f80000`, and decompressed Linux entry `0x803976c0`. The full MTD partition ranges are recorded in `docs/hardware-map.md` and `logs/serial-boot-2026-11-30.txt`.

Generic BCM963xx CFE notes describe serial key interruption and a TFTP `run` path that loads into SDRAM. This router's own CFE image independently confirms a host/TFTP run mode, but not command syntax or image format. The older note is still only a family reference, not exact-build instructions. [Broadcom BCM963xx bootloader application note](https://raw.githubusercontent.com/Noltari/cfe_bcm63xx/master/bcm963xx_bootloader_appnote.pdf)

The 2006 BCM963xx application note documents a `c` configuration flow followed by `r` to download and run a `vmlinux` file from a TFTP host; its `f` flow writes flash. The ZTE CFE image has matching host-run fields but is a newer, customized BCM963381 build. Its live prompt has not been inspected, so those commands remain unverified. Do not invoke `c`, `r`, or guessed `boot` syntax before read-only prompt inspection.

The public `openwrt-es/cfe-bcm63xx` source repository README lists builds for BCM6338, BCM6348 and BCM6358 only; it does not provide a BCM63381 build. The exact ZTE CFE binary proves its host/TFTP option exists, but not the invocation or successful NetBSD handoff. [Public CFE source repository](https://github.com/openwrt-es/cfe-bcm63xx)

### Source review order

Official source paths reviewed online; inspect locally and follow references before writing a board port:

1. `sys/arch/evbmips/` platform startup and `sys/arch/evbmips/conf/` configs; compare expected entry arguments with the router's CFE handoff. The tree contains platform-specific startup/configs for Malta, Atheros and others, but no BCM63xx board config.
2. `sys/arch/mips/cfe/cfe_api.c` and `cfe_api.h` provide a candidate CFE firmware callback API. `cfe_init()` requires a firmware handle and entry point; the serial log does not show whether this router passes those values to Linux or NetBSD. Do not assume the API is callable after CFE transfers control.
3. `sys/arch/mips/` CPU support, exception vectors, cache/TLB and secondary CPU startup. Linux identifies BMIPS4350 V8.1; start any first NetBSD kernel with SMP disabled until single-CPU startup is understood.
4. MIPS clock/compare timer and interrupt framework; map BCM63xx IRQ 7/8 behavior to NetBSD's interrupt and clock APIs.
5. Existing serial console drivers; implement BCM63xx UART MMIO/baud/interrupt support based on saved Linux config and matching Linux driver source. A direct UART driver is the fallback if CFE console callbacks are unavailable.
6. Only then build a serial-only kernel and identify an exact CFE-compatible, non-flashing load method. The old CFE application note is not sufficient evidence for a command on this unit.

Official source references: [evbmips configs](https://github.com/NetBSD/src/tree/trunk/sys/arch/evbmips/conf), [evbmips startup](https://github.com/NetBSD/src/tree/trunk/sys/arch/evbmips/evbmips), [MIPS CFE API](https://github.com/NetBSD/src/tree/trunk/sys/arch/mips/cfe).

### BCM63381 public source reference (sibling board)

The official TP-Link TD-W9970 V1 GPL archive was found and downloaded. It contains Broadcom SDK `4.16L.03`, a Linux `3.4rt` tree and BCM63381-specific sources. A small source subset is retained under `references/tplink-w9970-gpl/`; source URL, archive SHA-256 and the board-variant caveat are recorded in that folder's README. This is a sibling BCM63381 reference, not the Speedport's vendor source.

Confirmed directly in the sibling source and consistent with the ZTE observations:

- UART physical bases `0xb0000280` and `0xb00002a0`; KSEG1 aliases are `0x10000280` and `0x100002a0`.
- UART logical IRQ IDs are 8 and 9, matching the ZTE `/proc/interrupts` and captured tty map.
- The sibling `UartChannel` is not 16550: its control/config/FIFO control are byte offsets `1/2/3`, `baudword` at `4`, FIFO levels/config at `8..11`, interrupt mask/status at `0x10/0x12`, and `Data` at `0x16`. This does **not** match the ZTE's running Linux `serial_bcm63xx.h` map, which records FIFO at `0x14`; do not transplant the sibling struct. The shared base and IRQ matches are useful, while the register-layout mismatch calls for obtaining/inspecting the exact ZTE driver header or disassembly before implementing the NetBSD UART.
- BCM timer block base is `0xb00000c0`; four control registers start at offset `0`, four counters at `0x10`, mask at `0x20`, and status at `0x24`.
- The chip header defines MIPS timer interrupt line 7. Separately, it gives the Broadcom peripheral timer logical ID 56. The ZTE runtime `/proc/interrupts` labels IRQ 7 as `timer`, supporting the CPU Count/Compare clockevent inference; do not mistake it for peripheral timer 56.
- The sibling UART driver configures a 14.7456 MHz UART clock and 16-byte FIFOs. These are board driver settings, not yet confirmed for the ZTE.

References: `references/tplink-w9970-gpl/GPL_W9970V1/4.16L.03/shared/opensource/include/bcm963xx/63381_map_part.h`, `63381_intr.h`; `bcmdrivers/opensource/char/serial/impl1/bcm63xx_cons.c`; and `bcmdrivers/opensource/char/timer/impl1/bcm963xx_timer.c`. Next review should trace `prom.c` and `setup.c` for the sibling CFE handoff, then compare assumptions against the ZTE's actual CFE entry and memory map. Do not transplant its board parameters or boot procedure.

PROM/startup review: sibling `arch/mips/bcm963xx/prom.c` treats `fw_arg0` as `argc` and `fw_arg1` as the `argv` pointer, copies command-line arguments, then reads a Broadcom boot-loader parameter block using magic/buffer words immediately before `_text` (with a NAND-image fallback offset). It obtains board identity through Broadcom NVRAM routines. `setup.c` gets RAM size through `getMemorySize()` and, in the DSL configuration, excludes a tail reservation for DSL SDRAM. This reveals extra assumptions in the Linux boot path; it does not establish that ZTE CFE passes these arguments to a different kernel, that the same parameter block exists in the ZTE image, or that the CFE API remains callable after handoff.

### Linux kernel cross-reference

The saved kernel config identifies `CONFIG_MIPS_BCM963XX=y`, `CONFIG_CPU_MIPS32_R1=y`, big-endian MIPS, `CONFIG_SMP=y`, `CONFIG_BCM_SERIAL=y`, `CONFIG_BCM_SERIAL_CONSOLE=y`, and `CONFIG_BCM_SERIAL_IMPL=1`. The saved kallsyms contains BCM63xx interrupt functions (`plat_irq_dispatch`, `mask_ack_brcm_irq`, `BcmHalMapInterrupt`) and UART functions (`bcm63xx_int`, `bcm63xx_set_termios`, `bcm63xx_console_write`). These names narrow the Linux source versions/files to retrieve; symbol names alone do not reveal complete register semantics.

An older OpenWrt BCM63xx source tree exposes separate interrupt definitions for BCM6338/6345/6348 generations. It is useful for family background only; it does not identify BCM63381B0 register offsets and must not be copied as the board map. [Older BCM63xx interrupt header](https://git.wut.ee/qi-hardware/openwrt-xburst/src/commit/d2cb36d9c515ecd3f94864082cfe86f75796eeaf/target/linux/brcm63xx/files/include/asm-mips/mach-bcm963xx/bcm_intr.h)

### Vendor source availability

Searches for `963381REF2`, Linux `3.4.11-rt19`, and `V1.0.0_OTET06A` did not locate a public GPL archive matching this ZTE firmware. The official TP-Link TD-W9970 V1 BCM63381 archive is the closest source tree found; its retained subset and mismatches are documented above. ZTE's official open-source portal says that when a device is not listed, GPL-covered source can be requested from `tech.sp@zte.com.cn`; no request has been sent. Ask specifically for the GPL source corresponding to the Speedport Entry 2i `V1.0.0_OTET06A` / `3.4.11-rt19` firmware, including the BCM63381 BSP, UART/IRQ/timer drivers, CFE integration, and build config. [ZTE Open Source portal](https://opensource.ztedevices.com/)

Runtime captures were taken from the router over its existing local Telnet service on 2026-11-30. Only selected `/proc` metadata was saved; no credentials or configuration databases were copied. `cpuinfo.txt` confirms `963381REF2`, two BMIPS4350 V8.1 processors, and 598/606 BogoMIPS. `cmdline.txt`, `meminfo.txt`, `mtd.txt`, `iomem.txt`, `interrupts.txt`, `cpuinfo.txt`, `tty-drivers.txt`, and `modules.txt` are in `logs/netbsd-proc-2026-11-30/`.

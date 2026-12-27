# ZTE OTE-Speedport Entry 2i — hardware map and serial notes

![Hardware and drivers](../images/hardware.svg)

How to connect the serial console: [serial-console.md](serial-console.md).

## Confirmed from the router

- Board/platform string: `963381REF2`.
- Bootloader from the serial capture: Broadcom CFE `1.0.38-116.118` for `BCM963381` (32-bit, big-endian), built 2017-11-16.
- SoC details printed by CFE: Broadcom `BCM63381B0`, MIPS at 600 MHz, DDR at 400 MHz, bus at 300 MHz.
- Physical RAM reported by CFE: 134217728 bytes (128 MB).
- Flash chip reported by CFE: Winbond `W25N01GV` SPI NAND, 131072 KB (128 MiB), 128 KB erase blocks.
- CFE boot map reports two firmware slots: slot 0 is current and slot 1 is the backup; neither is marked bad in this capture.
- CFE proceeds through `Entering norm mode` and starts Linux. No interactive CFE prompt or autoboot interruption was observed in this capture.
- SoC: Broadcom BCM63381; Linux reports Broadcom BMIPS4350 V8.1 with two CPU entries.
- Linux: `3.4.11-rt19` (2018 firmware).
- Memory: `/proc/meminfo` reports `MemTotal: 122440 kB` (about 120 MiB visible to Linux; consistent with 128 MB installed).
- Flash map from `/proc/mtd`:
  - `mtd0` boot, `mtd1` tag
  - `mtd2` userconfig, `mtd3` backconfig, `mtd4` defconfig
  - `mtd5` log, `mtd6` env
  - `mtd7` rootfs1, `mtd8` rootfs2, `mtd9` filesystem
- Wi-Fi: Broadcom BCM43227 driver reported in `dmesg`.
- DSL: ADSL/ATM/PTM driver stack is loaded.
- Ethernet: switch/network drivers are loaded; `eth0` reported link up at 100 Mbps full duplex. `eth0`–`eth3` are initialized.
- USB: EHCI USB 2.0 and OHCI USB 1.1 host drivers start; each reports one logical port. This does not yet prove there is an externally accessible USB socket.
- Voice: Si3226x / ProSLIC reports two channels.
- Serial: `/sbin/getty ttyS0 115200` is running. `/proc/tty/drivers` lists Broadcom `ttyS0` and `ttyS1`; only `ttyS0` is confirmed to have a login process.
- `/proc/cmdline`: `root=31:9 ro rootfstype=jffs2 irqaffinity=0`; root filesystem is mounted read-only.
- Some tools are absent (`uname`, `grep`, `netstat`) and `/sys` is empty/unavailable in this firmware.
- `dropbear` and `telnetd` processes were present in `ps` at the time of inspection.

## Serial console (working, 2026-11-29/30)

- UART header pins identified by the user with a multimeter (GND by continuity, VCC ~3.3 V left unconnected, TX/RX crossed). Adapter: Prolific **PL2303G** USB-to-TTL, 3.3 V. On the Mac it appears as `/dev/cu.PL2303G-USBtoUART…`; the suffix changes between sessions, so check with `ls /dev/cu.*`.
- Settings confirmed: **115200 8-N-1, no flow control**.
- macOS gotcha: running `stty` first and then `cat` on the device produced garbage, because opening the port again reset the baud rate. Capturing with Python `pyserial` (which sets the baud rate when it opens the port) gave clean text (99.9% printable).
- Full boot is visible: CFE banner → `Entering norm mode` → Linux → `(none) login:`. **No autoboot-interrupt prompt** is printed by CFE.
- The serial `login:` is a Linux login. The web-admin credentials are rejected there (`Login incorrect`).
- Captures: `logs/serial-boot.txt` (earlier) and `logs/serial-boot-2026-11-30.txt`. The 2026-11-30 capture shows two CFE starts: the first Linux boot was cut off with no panic message (most likely a second power interruption), and the second boot reached `login:` normally.

## UART hardware (from the Linux boot log)

```
Serial: BCM63XX driver $Revision: 3.00 $
ttyS0 at MMIO 0xb0000280 (irq = 8) is a BCM63XX
ttyS1 at MMIO 0xb00002a0 (irq = 9) is a BCM63XX
```

- ttyS0 physical base **`0x10000280`** (KSEG1 `0xb0000280`), IRQ 8. ttyS1 at `0x100002a0`, IRQ 9.
- It is Broadcom's own UART, **not a 16550**. Register offsets from Linux `include/linux/serial_bcm63xx.h`: CTL `0x00`, BAUD `0x04`, MCTL `0x08` (TX FIFO fill level in bits 24–28), EXTINP `0x0c`, IR `0x10`, FIFO `0x14`. The Linux driver uses 32-bit raw (big-endian) accesses.
- Live register readback (`dw 10000280 5`): CTL `00e03700` (TX, RX and baud generator enabled; 8 data bits, 1 stop bit, no parity), BAUD `0000000d` (13, ≈115200 with a 50 MHz clock), MCTL `00004000` (TX FIFO empty), EXTINP `00000000`, IR `08008438`.
- **Verified:** `sw 10000294 41` (write `0x41` to the FIFO register) put exactly one byte `A` on the serial line.

## Root shell over telnet

- Telnet is enabled on this unit (via the `backup/telnet-enabled-restore.bin` config) at `192.168.1.1:23`. The Mac on the bench is `192.168.1.2` (interface `en8`).
- macOS no longer ships `telnet`; use `nc 192.168.1.1 23`.
- Login `admin` with the web-admin password gives a **root BusyBox v1.17.2 (ash)** shell (`#` prompt), not a restricted CLI.
- The `Login:` prompt times out after 60 seconds.
- Long pasted command lines are silently dropped by the shell. Short lines (under ~80 characters) work.
- Router commands must be typed inside the telnet terminal window, not in a local Mac shell.

## Tools on the router (stock firmware)

- Present: `dw`/`dh`/`db` (read physical memory), `sw`/`sh`/`sb` (write physical memory), `memaccess`, `memtool`, `dumpmem`, `setmem`, `insmod`/`rmmod`/`lsmod`, `wget`, `tftp`, `dmesg`, `vsftpd`, `dropbear`, `telnetd`, `/dev/mem`.
- `dw`/`sw` syntax: `dw <phys addr hex> <count>`, `sw <phys addr hex> <value> [...]`. With several values, `sw` writes them to **consecutive** addresses.
- Absent: `nc`, `id`, `uname`, `grep`, `netstat`, `devmem`. `telnetd` does not accept a custom `-p` port in this build.
- Kernel exposes `/proc/config.gz` and `/proc/kallsyms`. Modules live in `/lib/modules/3.4.11-rt19/{kernel,extra}`; 15 modules are loaded at boot (`wl`, `bcm_enet`, `adsldd`, …).
- Kernel build: `Linux 3.4.11-rt19 … gcc 4.6.2 (Buildroot 2011.11) #1 SMP PREEMPT Mon Mar 19 17:38:03 CST 2018`.
- Writable RAM filesystems: `/var` (tmpfs, 20 MB) and `/mnt` (tmpfs, 16 KB). The root filesystem is read-only jffs2.
- Free RAM after boot: about 47 MB (`MemFree: 48644 kB`).
- Files can be copied from the router to the Mac with the router's `tftp -p … 192.168.1.2 <port>` if a TFTP server is running on the Mac.

## Notes for the NetBSD idea

- The CPU is a standard MIPS32 big-endian core (BMIPS4350), unlike the Lexra core in the H108N. The H108N NetBSD port (`Gyuri1999/h108n-netbsd`) is a method guide, not a drop-in: the SoC, interrupt controller, timer and UART are different.
- A NetBSD console driver for this board needs the BCM63XX UART layout above, not 16550 code.

## Additional read-only mapping (2026-11-30)

Collected over the router's local Telnet service; only selected `/proc` metadata was saved under `logs/netbsd-proc-2026-11-30/`. No configuration database or credential was copied.

- `/proc/cmdline`: `root=31:9 ro rootfstype=jffs2 irqaffinity=0`.
- Boot log says CFE selected slot 0, decompressed its image and jumped to `0x803976c0`. It reports `Boot Address: 0xb8000000`, slot 0 start `0x00f00000`, slot 1 start `0x02400000`, and the Linux command line above. The exact CFE partition contains a configurable host/TFTP run option and default host filename `vmlinux`; the live prompt and exact non-flashing invocation remain unverified.
- `/proc/iomem` reports System RAM at `0x00000000-0x07ecdfff` (length `0x07ece000`); `/proc/meminfo` reports 122440 kB. The boot log also reports 128 MiB physical RAM and `DSL SDRAM reserved: 0x132000`; the difference from 128 MiB is accounted for by that reservation.
- `/proc/interrupts`: BCM63xx timer IRQ 7, serial IRQ 8, DSL IRQ 16, WLAN IRQ 36, voice IRQ 92, OHCI IRQ 112, EHCI IRQ 113. Exact decoded kernel/driver evidence maps Ethernet RX channel 0 to IRQ23; the Ethernet driver registers IRQ57 for the BCM63381 PHY event. TX DMA IRQ behavior remains unresolved.
- `/proc/timer_list`: both CPUs use the MIPS clock event with `mips_next_event`, `mips_set_clock_mode`, and periodic tick handling; reported resolution is 999848 ns. A static summary is kept in `logs/netbsd-proc-2026-11-30/timer-summary.txt`.
- The boot log reports W25N01GV NAND with 128 KiB blocks. It lists partition ranges (start inclusive, end exclusive): boot `0x000000-0x220000`, tag `0x220000-0x320000`, userconfig `0x320000-0x4a0000`, backconfig `0x4a0000-0x620000`, defconfig `0x620000-0x7a0000`, log `0x7a0000-0x920000`, env `0x920000-0xaa0000`, rootfs1 `0xf00000-0x2400000`, rootfs2 `0x2400000-0x3900000`, filesystem `0x10a0000-0x2020000`. `/proc/mtd` confirms 128 KiB erase size. NAND page/OOB geometry remains unknown; do not write to flash.
- CFE identifies slot 0 as current and slot 1 as backup. Its log shows kernel magic head blocks 120 and 288, respectively; filesystem start for the selected slot is `0x10a0000`, length `0xf80000`.
- The active `/dev/mtdblock7` (`rootfs1`) was read and transferred over local TFTP without writing to flash. Its header and LZMA stream were decoded into a 5,105,152-byte raw MIPS kernel with entry `0x803976c0`. The full slot, kernel region and kernel are preserved under `references/zte-runtime/`; hashes and header details are in `references/zte-runtime/README.md`.
- Official NetBSD/evbmips documentation lists several MIPS platforms but not BCM63xx/BCM63381, so this router needs board/SoC support in addition to generic MIPS code: [NetBSD/evbmips supported hardware](https://wiki.netbsd.org/ports/evbmips/).
- `/proc/cpuinfo` confirms two BMIPS4350 V8.1 processors on `963381REF2` (598/606 BogoMIPS).
- `/proc/tty/drivers` confirms the `bcmserial` driver for ttyS0/ttyS1; ttyS0 IRQ 8 was also seen in `/proc/interrupts`.
- UART RX was confirmed on 2026-11-30: sending one carriage return at the existing serial Linux login prompt produced `(none) login`. TX had already been confirmed separately. No credentials or shell commands were sent; see `logs/serial-uart-rx-2026-11-30.txt`.
- `bcm_enet` is loaded. RX channel 0→IRQ23, RX channels 1–3→IRQ24–26, and driver registration of IRQ57 are mapped. Physical LAN jack→switch/PHY mapping and exact TX IRQ behavior remain unresolved.
- `/proc/bus/pci/devices` and the filtered `dmesg` summary identify Broadcom PCI devices: bridge `14e4:6338`; WLAN `14e4:a8db` at bus 02 device 00 with a 32 KiB MMIO BAR; EHCI `14e4:6300` at `0x1000c300`, IRQ 113; OHCI `14e4:6300` at `0x1000c400`, IRQ 112. The PCI WLAN is consistent with the previously observed BCM43227 driver. Captures are under `logs/netbsd-proc-2026-11-30/`.
- `/proc/ioports` exposes the BCM63xx PCI I/O window `0x11700000-0x1170ffff`. No legacy serial I/O ports are listed; the known UART is MMIO.
- `/proc/partitions` agrees with the MTD block sizes; it adds no new flash offsets. `/proc/devices` confirms character major 4 for ttyS and major 90 for MTD.

## CFE boot control (2026-12-04, static analysis of `zte-cfe-mtd0.bin` + serial test)

- **CFE-ROM abort key is `a`** (not space). Code at file offset `0xad0` reads one UART byte and compares it with `0x61`. The resulting `CFE-ROM WAS ABORTED` menu is a Broadcom template: `c` continues the normal boot, `p`/`s` only print `p was pressed` / `s was pressed` (function table at `0xd44`). It does **not** lead to a `CFE>` prompt. Test with spaces (`logs/cfe-abort-test.txt`) booted normally, as expected.
- **`boot mode` vs `norm mode`**: CFE-RAM prints `Entering boot mode ...` when a GPIO check returns 1, otherwise `Entering norm mode ...` and sets run mode 3 (Linux later prints `bootPara.runmode=3`). The check (around file offset `0x40498`) clears bits `0x20`, `0x40`, `0x100` in `GPIODir[1]` (`0xb0000184`) and returns 1 only if the same bits read **low** in `GPIOio[1]` (`0xb0000198`) for 10 polls. Per the sibling `63381_map_part.h` (`GPIODir[5]` at `0x00`, `GPIOio[5]` at `0x14`) these are **GPIO 37, 38 and 40**. That points to active-low inputs held at power-on; which buttons (if any) drive GPIO 37/38/40 is unverified. A power-on with Reset+WLAN+WPS held (2026-12-04) still printed `Entering norm mode`. Boot mode is also entered when no CSP image can start (`Two CSP image can't start up, the board will run boot mode!`). Boot mode contains the `CFE>` prompt and a micro_httpd upload page (`upload.html`).
- CFE-RAM code/data load around `0x80601000` (file-to-address delta near `0x805e0ff0`; exact mapping not settled).
- **Image format** is ZTE "CSP": CFE checks a version head (`verifyCspHead`, `verifyCspJffsAndVmlinuz`, tag/image CRC, chip ID, upgrade keys for web uploads). Version heads sit at the end of each slot's filesystem: slot 0 head `0x2020000`, slot 1 head `0x3520000` (from Linux `BOOT INFO`, `dwHeadRealPhyAddr`). `bootPara.bootWhichImg=0`.
- None of this is needed for RAM-loading our code: `loader/` boots from the running stock Linux with `insmod`.

## Safety

Do not write to `/dev/mtd*`, especially `mtd0` (`boot`). A wrong flash write can prevent the router from booting. Keep Telnet isolated to the local LAN; Telnet does not encrypt traffic.

Never run these router tools: `fw_flashing`, `boot_flashing`, `flashctl`, `boot_retread`, `nvram` (flash/NVRAM writers), and `fw`/`fh`/`fb` (fill memory ranges). Use `sw` only on addresses whose register meaning is known, and with a single value.

Do not record passwords in this file. They are in `sensitive/`, which is excluded from Git.

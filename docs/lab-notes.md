# Lab notes: first mapping of the router

How the router was mapped before the port existed, and the read-only mapping
tools. Paths are from the top of the repository. `backup/`, `logs/`,
`sensitive/`, the vendor sources and the stock binaries are local only and
not in Git.

## Contents

- `backup/original-router-backup.bin` — original config backup exported from this router.
- `backup/telnet-enabled-restore.bin` — config package generated with the official ZTE Config Utility and accepted by this router.
- `docs/hardware-map.md` — hardware, flash, firmware-slot and serial-console notes.
- `docs/netbsd-mapping-checklist.md` — read-only data collection and bring-up plan for a NetBSD port.
- `docs/multi-router-support.md` — scope, current limits, and roadmap for supporting routers from multiple vendors (including Huawei).
- `references/tplink-w9970-gpl/` — selected files from TP-Link's official BCM63381 sibling-board GPL source, with archive hash and caveats; not ZTE board source.
- `logs/serial-boot.txt` — serial capture containing CFE and Linux boot output.
- `logs/serial-boot-2026-11-30.txt` — second serial capture (two CFE starts; the second boot reaches `login:`).
- `logs/netbsd-proc-2026-11-30/` — selected read-only runtime metadata collected for NetBSD mapping (no credentials/config database).
- `logs/kernel-config-3.4.11-rt19.gz` — the running kernel's `/proc/config.gz`, copied from the router over TFTP.
- `logs/kallsyms-3.4.11-rt19.txt` — the running kernel's `/proc/kallsyms` symbol table, copied the same way.
- `tools/zte-config-utility/` — upstream ZTE configuration decoder/encoder.
- `tools/derive_key_speedport.py` — prompt-based helper for deriving this model's config key. It does not store entered values.
- `tools/serial_capture.py` — standalone read-only serial capture for the Mac (pyserial, 115200 8-N-1). It never writes to the port.
- `tools/bench_tftpd.py` — tiny TFTP server for the bench LAN (unprivileged port). Files the router uploads land in `<dir>/in/`; files in `<dir>/out/` can be downloaded by the router.
- `tools/netbsd_mapper.py` — read-only analyzer for this ZTE case; it summarizes the checklist/artifacts and extracts sanitized facts from a text capture.
- `tools/netbsd_mapper_server.py` — multi-router browser interface, bound only to `127.0.0.1` for local viewing.
- `router-cases/` — separate router profiles and sanitized finding summaries. `zte-zxhn-h108n-v2-5/` holds repository-reported reference facts at unverified confidence; compare them with the connected unit. Raw captures are not stored here.
- `tools/decode_backup_interactive.py` — derives the key and decodes the original backup into `sensitive/` without printing the key.
- `sensitive/` — local-only copies of decrypted config and derived key, plus the router-label photo when available. This folder is excluded from Git.

The sensitive files contain Wi-Fi, administrator, WAN and VoIP credentials. They are kept separately from the other artifacts and excluded from Git.

## What we found (2026-11-29/30)

Details are in `docs/hardware-map.md`. Short version:

- **Serial console works**: PL2303 adapter, 115200 8-N-1. CFE prints its banner but offers no autoboot-interrupt prompt. Linux boots to `login:`.
- **Root shell**: telnet `192.168.1.1:23` (`nc 192.168.1.1 23` on macOS), user `admin` with the web-admin password, gives root BusyBox 1.17.2.
- **CPU**: Broadcom BMIPS4350 V8.1 (2 threads), standard MIPS32 big-endian. 128 MB RAM, ~47 MB free after boot.
- **UART**: ttyS0 at physical `0x10000280`, IRQ 8, Broadcom BCM63XX type (not 16550). Writing `0x41` to the FIFO register (`sw 10000294 41`) printed `A` on the serial line.
- **Router tools**: `dw`/`sw` (physical memory read/write), `insmod`, `wget`, `tftp`. No `nc`, no `devmem`.
- **Kernel**: Linux 3.4.11-rt19, gcc 4.6.2 (Buildroot 2011.11). Its `/proc/config.gz` and `/proc/kallsyms` are saved in `logs/`.

## Bench tools

Serial capture (adapter name changes between sessions; check `ls /dev/cu.*`):

```sh
python3 tools/serial_capture.py /dev/cu.PL2303G-USBtoUART11230 logs/serial-new.txt
```

TFTP server on the Mac's bench address, then on the router `tftp -p -l /proc/<file> -r <name> 192.168.1.2 6969`:

```sh
python3 tools/bench_tftpd.py 192.168.1.2 6969 /tmp/speedport-tftp
```

Stop either one with Ctrl-C. macOS may ask once to allow incoming connections for Python.

## Summarize mapping progress

Run the read-only analyzer from this folder:

```sh
python3 tools/netbsd_mapper.py
```

The browser interface supports this ZTE case and additional router profiles. Start it with buttons:

```sh
python3 tools/netbsd_mapper_server.py
```

Open `http://127.0.0.1:8765/` in the browser. The interface is in English. The router selector switches between the saved ZTE case and profiles you create with “New router profile…”. Each new profile starts with a generic hardware checklist and stores metadata you enter (vendor, model, SoC, CPU, architecture, bootloader, serial-console notes and serial framing defaults). Captures are analyzed in memory and raw capture data is not saved. After analysis, “Save sanitized findings to profile” stores only the parser's recognized facts, source label, timestamp and selected confidence in `router-cases/<profile>/findings.json`; the default confidence is “Needs review”.

The Telnet panel can connect to a router on a private or link-local address, then run a fixed read-only Linux/BusyBox inventory (`uname`, selected `/proc` metadata and `dmesg`). It does not accept arbitrary shell commands. The Broadcom `ethswctl` query runs only for the built-in Speedport profile. The analyzer summarizes observed platform, memory, UART, interrupt, storage and network facts and lists areas that still need evidence; this is not a completion percentage or proof of NetBSD driver support. The username and password are not saved; the session stays in memory until you disconnect or stop the server. Telnet is unencrypted, so use it only on a trusted local network.

The serial panel lists serial devices visible to the Mac when `pyserial` is installed (`python3 -m pip install pyserial`). It supports per-router baud rate, 5–8 data bits, N/E/O parity and 1/1.5/2 stop bits; flow control is disabled. The ZTE profile defaults to 115200 8-N-1. Select the USB-serial device, start capture, manually power-cycle/reboot the router when you are ready to capture its boot log, then choose “Stop and analyze”. The UI reads serial input only, keeps the capture in memory, extracts recognized facts, and discards the raw bytes. It does not send console commands or save a log file. Check the adapter voltage and pinout first: use the correct TTL level, connect ground and router TX to adapter RX, and do not connect VCC. Opening some USB-serial adapters can toggle DTR/RTS, so keep those lines away from router reset pins.

Stop the local server with Ctrl-C. It binds to loopback only. Selected captures are sent to that local server for in-memory analysis and are not written to disk or sent to an external service.

To inspect a saved text capture without copying its raw contents into the report:

```sh
python3 tools/netbsd_mapper.py --capture /path/to/router-output.txt
```

Use `--json` instead of Markdown for machine-readable output. The analyzer reads only its explicit allowlist and the mapping checklist; it skips `backup/`, `sensitive/`, and configuration partitions. It reports checklist gaps, recommended next steps, and recognized sanitized facts from the capture, including supported RAM, boot handoff, kernel console and UART details. It does not modify the checklist or router.

## Decode the original backup

Use Python 3 and install the utility dependency in a virtual environment:

```sh
cd tools/zte-config-utility
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
cd ../..
tools/zte-config-utility/.venv/bin/python tools/decode_backup_interactive.py
```

The interactive script asks for label values with terminal echo disabled, stores the derived key and decoded XML in `sensitive/`, and suppresses decoder output that would reveal the key. This local utility copy has one type-annotation compatibility edit for Python 3.9; cryptographic and file-format logic are unchanged.

## Handling

The original backup and decoded XML can contain Wi-Fi, administrator, WAN and VoIP credentials. Keep this folder private and do not upload or commit it. The `.gitignore` excludes the backups, logs, XML and key files from Git.

Do not flash arbitrary firmware or write to `/dev/mtd*`. The restore package is a configuration backup for this exact router, not an operating-system image.

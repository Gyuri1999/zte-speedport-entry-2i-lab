# spboot — Speedport loader (stock Linux → our code)

Same idea as `h108n-netbsd/loader`: the router's own Linux fetches a module
over TFTP and `insmod` hands the machine to our code. No flash or CFE writes;
a power cycle restores the stock system.

What differs from the H108N:

| | H108N | Speedport |
|---|---|---|
| vermagic | `2.6.30.9-g597a8e2d-dirty mod_unload RLX 32BIT ` | `3.4.11-rt19 SMP preempt mod_unload MIPS32_R1 32BIT ` |
| `struct module` | 0x11c, init 0xbc, exit 0x114 | 0x13c, init 0xbc, exit 0x134 (read from stock `bcm_enet.ko`) |
| CPU flags | `-march=mips1 -mlexra` | `-march=mips32`, no compiler patch |
| irq off | R3000 `IEc` stack | MIPS32 `Status.IE` |
| SMP | single CPU | TP1 is parked first with `smp_call_function` |
| UART | 16550 | BCM63xx: TX fill `MCTL[28:24]`, FIFO at `+0x14` |

## Build

```sh
TOOLS=/Volumes/nbsd63381/tools/bin sh loader/build.sh
```

## Test order (one risk at a time)

Mac: serial console open with `tools/serial_term.py`, and a TFTP server
serving `loader/tftp` (`python3 tools/bench_tftpd.py 192.168.1.2 6969 <dir>`,
files in `<dir>/out/`). Router, in the telnet root shell:

```sh
cd /var
tftp -g -r spboot1.ko -l spboot1.ko 192.168.1.2 6969
insmod spboot1.ko
```

| Module | Expect on serial | Proves | After |
|---|---|---|---|
| `spboot1.ko` | `spboot: stage 1 … TP0/TP1` and `direct UART write … OK` | module format, our code, UART MMIO | `rmmod spboot`; Linux keeps running |
| `spboot2.ko` | `other thread parked`, then `spboot s2: bare metal…` | leaving SMP Linux works | router hangs: power cycle |
| `spboot3.ko` | `spboot s3: C on BCM63381, PRId=…` + `tick … count delta …` lines | C, stack, CPU Count timer | power cycle |

Results on the real router (2026-12-04):

- `spboot1.ko`: **works.** `insmod` accepted it, the direct UART line appeared on the serial console, `dmesg` shows `spboot: stage 1 … TP0` (insmod runs on TP0), `rmmod` clean. The `printk` line does not reach the serial console (ZTE keeps the console loglevel low); read it with `dmesg`.
- `spboot2.ko`: **works.** Serial showed `spboot: other thread parked` and `spboot s2: bare metal on BCM63381, Linux is gone` interleaved character by character, i.e. TP1 and TP0 printed at the same time. A handshake was added afterwards: TP0 now waits for TP1 to set `parked` before leaving Linux.
- `spboot3.ko`: pending.

If stage 1 fails, `insmod` prints an error and `dmesg` says why
(`version magic`, `Unknown symbol`, …); nothing is harmed.

## Known limitation

The TP1 park loop lives in a `kmalloc` page. Fine for these tests; before a
real NetBSD kernel the loop must move to RAM the kernel will not touch (or
TP1 must be held in reset through the CMT control register, `$22 sel 2`).

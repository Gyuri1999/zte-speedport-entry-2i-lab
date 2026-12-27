# Boot chain

![Boot chain](../images/boot-chain.svg)

## Flash

128 MB SPI NAND, blocks of 128 KB. Block numbers are decimal.

| Blocks | Offset | Contents | Written by us |
|---|---|---|---|
| 0–16 | `0x0000000` | CFE | never |
| 17–84 | `0x0220000` | tag, stock settings, log, env | never |
| 120–257 | `0x0f00000` | slot 0: stock firmware | never |
| 288–425 | `0x2400000` | slot 1: stock copy, or NetBSD | only on request |
| 896, 897 | `0x7000000` | NetBSD settings, two copies | by the web interface |

`bcmnand` refuses writes outside blocks 896–959. Setting
`hw.bcmnand.slot1=1` adds 288–425. CFE and slot 0 cannot be written at all.

## From RAM

```
CFE → stock Linux (slot 0) → insmod spkboot.ko → NetBSD
```

`spkboot.ko` is a Linux kernel module that carries the whole NetBSD image. It
stops the second CPU thread, turns interrupts off, copies NetBSD to
`0x80010000`, verifies the copy and jumps. A flat image above about 12.4 MB
does not verify, so `build_kboot.sh` refuses it.

## From flash

```
CFE → spboot1 (slot 1) → NetBSD
```

CFE looks at the version head at the end of each slot. A slot is good when
its magic numbers and three CRC-32 sums are right; there is no signature. Of
two good slots the one with the larger sequence number starts, and equal
numbers give slot 0.

CFE unpacks to `0x80010000` while running at `0x80601000` itself, so what it
unpacks must stay below about 5.9 MB. NetBSD is 12 MB. That is why
`loader/stage1` exists. `spboot1`:

1. copies itself and the packed kernel to `0x81000000`,
2. waits 3 seconds for the word `stock` on the serial console,
3. checks and unpacks NetBSD, checks the result, and jumps.

The word `stock` erases block 425, the head of slot 1, and resets. CFE then
finds only slot 0 good and starts the stock firmware, which later rebuilds
slot 1 by itself.

CFE falls back to the other slot only for a bad CRC or format. An image that
passes the checks and then hangs is started again every time, so the serial
console is needed for the way back.

## What NetBSD has to do after CFE

| Left by CFE | Needed | Where |
|---|---|---|
| Second thread asleep in CFE's memory | never raise Cause SW0 | `machdep.c` |
| Switch and PCIe without power | PMC commands | `machdep.c` |
| Flash with ECC off | set-feature `0xb0` = `0x18` | `bcmnand.c` |
| Ethernet PHYs without DLL bypass | `0x100050a8` bit 1 | `bcmeth.c` |
| Switch cut off from the CPU's DMA | switch `0xa8` bit `0x1000` | `bcmeth.c` |
| Switch's CPU port with link down | switch `0x0e` = `0x8b` | `bcmeth.c` |
| PCIe devices not allowed to reach RAM | PCIe `0x40ac` = 1 | `bcmpcie.c` |
| PCIe interrupts masked | write `0x1e` to PCIe `0x940c` | `bcmpcie.c`, since #89 |
| PCIe core in reset, bridge blank | release, program buses and windows | `bcmpcie.c` |
| Wi-Fi chip without address | write its BAR | `bcmpcie.c` |

Register details are in the [roadmap](netbsd-router-roadmap.md).

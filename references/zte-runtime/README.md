# Runtime Ethernet module

`bcm_enet.ko` was uploaded from the running ZTE router over the local TFTP
bench. It is an ELF32, big-endian MIPS32 relocatable module, 289,016 bytes,
BuildID `a05f2c01ae61d75de8d7764137078c3d9326e7cf`, SHA-256
`eadc3de90adf82de5c66949560d5bb2c9d9c2ba0d15ddd0a6cc7218fe62a19e4`.

## Static analysis

The unstripped symbol table exposes these routines and objects:

| Symbol | Module offset | Size | Notes |
| --- | ---: | ---: | --- |
| `logicalport_to_vport` | `0x70` | `0x20` | Eight 32-bit entries; initialized to `0xffffffff` |
| `vport_to_logicalport` | `0x90` | `0x24` | Entries 0–7 initialized to the identity mapping; entry 8 is `0xffffffff` |
| `enet_logport_to_phyid` | `0x3618` | `0x64` | Logical-port to PHY-ID routine |
| `enet_sw_port_to_phyid` | `0x6124` | `0x5c` | Switch-port to PHY-ID routine |
| `ethsw_port_to_phyid` | `0x6598` | `0x14` | Another switch-port/PHY lookup routine |
| `bcmeapi_map_interrupt` | `0x11808` | `0x54` | Ethernet interrupt mapping routine |
| `enet_add_rxdma_channel` | `0x140a8` | `0xdc` | RX DMA channel setup helper |
| `cur_txdma_channels` | `0x1c4` | 4 | Current TX DMA channel count/state |
| `cur_rxdma_channels` | `0x1c8` | 4 | Current RX DMA channel count/state |

The presence of switch-port, logical-port, PHY-ID and vport translation in
this exact-board module is direct evidence that Linux interface names and
physical switch jacks do not necessarily share a simple numbering scheme.
The initial reverse table being all `0xffffffff` is consistent with runtime
population, but does not by itself prove when or how that happens. Strings
also confirm the driver reports switch port, logical port and PHY ID together.

The module imports `bcmPktDma_EthSelectRxIrq_Iudma` and Broadcom interrupt
enable/disable helpers from the built-in kernel. The selector and its runtime
mapping are decoded below.

We also retrieved the exact running `bcmxtmrtdrv.ko` (54,280 bytes; SHA-256
`4bd9ffaa3bee81934eebe4a51b264a91115c633bd951392488b233d8e008f495`). It is
the Broadcom ATM/PTM XTM driver, not the Ethernet packet-DMA implementation.
Its `bcmPktDma_Xtm*` imports and `bcmxapi_enable_rx_interrupt`/
`bcmxapi_disable_rx_interrupt` wrappers document the DSL DMA side, but do not
resolve Ethernet IRQ mapping. File: `bcmxtmrtdrv.ko` in this directory.

## Active firmware slot read

The router's `/proc/mtd` and boot log identify `mtd7`/`rootfs1` (offset
`0x00f00000`, size `0x01500000`) as active slot 0. Because BusyBox lacks
`dd`, the entire read-only block device `/dev/mtdblock7` was uploaded over
TFTP and saved as `zte-rootfs1.bin` (22,020,096 bytes; SHA-256
`01f7b3ee5be439814f59dcc13933583d63f6093b9fb29a63a0a9860215a6b2d9`).

The boot log puts the filesystem at absolute flash offset `0x010a0000`,
which is relative offset `0x001a0000` in `rootfs1`. The first `0x1a0000`
bytes have been extracted as `zte-slot0-kernel-region.bin` (SHA-256
`8a444e27536bc644e2c1ea797d8b01914767653aab62574f34388554ca903ee2`). At
offset `0x20`, the image header contains the entry address `0x803976c0`;
the value at `0x28` is `0x0019bc62`, the 1,686,626-byte LZMA container
starting at `0x2c`. A JFFS2 node starts at relative offset `0x1a0000`, which
corroborates the filesystem boundary.

The payload initially looked opaque because the LZMA stream does not start
at the 12-byte CFE kernel header. The header at offset `0x20` has load address
`0x80010000`, entry `0x803976c0`, and compressed length `0x0019bc62`. The LZMA
alone header starts at offset `0x2c` and declares a 4 MiB dictionary and
uncompressed size `0x004de600`. Decompression succeeds and yields exactly
5,105,152 bytes (SHA-256
`1a6fdc51e6b6526cdd983f4e2bed73a1379fb49bcc5eb9bd508c54b05df2ef6b`) in
`zte-vmlinux.bin`. It is a flat big-endian MIPS kernel image rather than an
ELF; its embedded version string matches Linux `3.4.11-rt19`. Runtime
addresses can be mapped into the image using load base `0x80010000`, while
the saved `/proc/kallsyms` provides symbol names and addresses.

## Ethernet IRQ code decoded from the exact kernel

`bcmPktDma_EthSelectRxIrq_Iudma` at runtime address `0x8022b730` is 44 bytes.
Its instructions select from the table at `0x803c5c30` for channels 1–3 and
return constant `0x17` (decimal 23) for channel 0 and out-of-range values.
The table words in the decompressed kernel are `24, 25, 26, 0`, so the
effective selection is:

| RX DMA channel | IRQ |
| ---: | ---: |
| 0 | 23 |
| 1 | 24 |
| 2 | 25 |
| 3 | 26 |

`bcm_enet.ko` calls this selector when setting up RX channels and passes the
result to `BcmHalMapInterrupt`. The live `/proc/interrupts` snapshot shows
IRQ 23 active (2058 counts) and IRQs 24–26 at zero, matching the configured
single active RX channel. This confirms IRQ23 for RX channel 0 from the exact
kernel, rather than relying only on the sibling header.

The exact `bcm_enet.ko` routine `bcmeapi_map_interrupt` also calls
`BcmHalMapInterrupt` with IRQ 57 for the BCM63381 chip path. This confirms the
driver's registration of IRQ57; the BCM63381 sibling header labels IRQ57 as
EPHY, consistent with the observed `brcm_57` counter.

TX IRQ/channel behavior is still unresolved. The exact driver initializes
TX DMA, but the inspected selector is RX-only and the captured interrupt
counters do not show activity on the sibling-header TX range 27–30. Do not
claim a target TX IRQ mapping until the exact TX path is decoded or observed.

## CFE boot partition

The complete `mtdblock0`/`boot` partition was read-only transferred as
`zte-cfe-mtd0.bin` (2,228,224 bytes; SHA-256
`e5e7145ff37fe13d305285becaf42c895279c62fd8ca9bece933dc55506dbd42`). Its
strings provide exact-board evidence that CFE has a configurable
`Run from flash/host/tftp (f/h/c)` boot parameter and a host-run filename
(example `vmlinux`). The prompt text explicitly says `h = tftpd from host`;
the meaning of option `c` is not established. CFE also has a boot-delay field
whose range text says `0=forever prompt`.

At offset `0x584`, the stored bootline reads
`e=192.168.1.254:ffffff00 h=192.168.1.100 g= r=f f=vmlinux i=bcm963xx_fs_kernel d=1 p=0 c= a=`.
Thus the stored values indicate router IP `192.168.1.254/24`, host IP
`192.168.1.100`, and default run mode `r=f` (flash). This is a stored
bootline; the live CFE prompt has not yet been entered to verify how this
firmware interprets or applies each parameter. The CFE binary includes
`help` and TFTP strings, and shows a host/TFTP boot option exists, but an
actual safe RAM/TFTP run has not been attempted. Do not use CFE `f`/flash
commands for this mapping task.

## Still unresolved

- Correlate physical LAN jacks to switch/logical/PHY IDs. The earlier
  `/proc/net/dev` counter experiment was inconclusive because bridge/switch
  counters moved together.
- Decode the exact TX DMA interrupt path or observe it in runtime counters;
  the RX channel 0→IRQ23, RX channels 1–3→24–26, and driver registration of
  IRQ57 are now confirmed from the ZTE kernel/module plus runtime evidence.
- Enter the CFE prompt on a planned reboot and use read-only `help`/status
  commands to verify the exact host-boot command and option `c`; do not change
  boot settings or run an image until its loading/entry expectations are
  known.

The host `objdump` lacks MIPS disassembly support. The RX/PHY conclusions
above came from manually decoding the relevant MIPS instructions and checking
them against the saved runtime IRQ counters.

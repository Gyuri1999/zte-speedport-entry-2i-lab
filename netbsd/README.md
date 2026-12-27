# NetBSD patches

Five patches against the `netbsd-11` branch of NetBSD, base commit
`bd093258827718678b6429ea385e8918c673db29`. Together they give exactly the
tree of `speedport-bcm63381` at commit `9101f9e53` in the fork
[`Gyuri1999/src`](https://github.com/Gyuri1999/src/tree/speedport-bcm63381),
which has the same work as 110 separate commits. Development happens there;
the patches are a snapshot.

| Patch | What it adds |
|---|---|
| `0001-mips-bmips4350-and-boot-marks.patch` | the BMIPS4350 CPU, soft interrupts on one Cause bit; temporary boot marks |
| `0002-evbmips-bcm63381-port-and-drivers.patch` | `sys/arch/evbmips/bcm63381` and the kernel configurations |
| `0003-b43-n-phy-code-from-linux.patch` | N-PHY and radio code of Linux b43 with a compatibility layer (**GPL-2.0**) |
| `0004-bcm63381ramdisk-router-userland.patch` | the memory disk: router scripts, daemons, web interface |
| `0005-net80211-802.11n.patch` | 802.11n in `net80211`: HT elements, A-MPDU in both directions, MCS rates |

```sh
git checkout bd093258827718678b6429ea385e8918c673db29
git apply /path/to/netbsd/patches/*.patch
```

## Board port, `sys/arch/evbmips/bcm63381/`

| File | |
|---|---|
| `machdep.c` | start-up, power domains, soft interrupt choice, reboot |
| `bcm63381_intr.c` | interrupt controller |
| `bcmuart.c` | serial console |
| `bcmeth.c` | Ethernet DMA and the switch: LAN, WAN, second LAN, mirroring |
| `bcmnand.c` | SPI NAND, with the write window |
| `bcmpcie.c` | PCIe root complex |
| `if_bnw.c` | Wi-Fi |
| `ifgw.c` | second Internet connection, counters and speed limit per device |

Kernel configurations: `BCM63381`, and `BCM63381_MD` with its root in memory.

## Router userland, `distrib/evbmips/bcm63381ramdisk/`

| | |
|---|---|
| `rc.router`, `router.conf` | turn the settings into a running router |
| `spwebd` | web server, JSON API and the page (`spwebd.html`) |
| `spupdate` | checks an update file and writes it to flash slot 1 |
| `spdhcpd`, `spdnsd` | DHCP server, DNS forwarder with block lists |
| `spmqtt` | state to an MQTT broker |
| `hostapd`, `wpa_supplicant` | small builds of the NetBSD ones |

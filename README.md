# NetBSD on the ZTE / OTE Speedport Entry 2i (Broadcom BCM63381)

A port of NetBSD 11 to the Speedport Entry 2i, the VDSL router that OTE /
Cosmote gave to its customers. It runs as a complete home router with its
own web interface: routing and NAT, Wi-Fi with WPA2, DNS filtering, VPN and
a set of tools for network technicians.

It is a sister project of [h108n-netbsd](https://github.com/Gyuri1999/h108n-netbsd),
which does the same for the ZTE ZXHN H108N.

![Dashboard](images/ui-dashboard.jpg)

> **Status:** everything below works when NetBSD is started from the running
> stock firmware, with nothing written to its flash partitions. Starting
> NetBSD **from flash** now gives Ethernet, the web interface, routing and
> the Wi-Fi access point as well; a run of many hours is being tested, and
> updating from the web interface is written but not used on a real slot
> yet. It is not ready for permanent use. See [docs/status.md](docs/status.md).

## What it does

| | |
|---|---|
| **Internet source** | A LAN port as WAN (DHCP, behind any modem or router), or another Wi-Fi network; both at once, chosen per LAN port |
| **Sharing** | Four switch ports and the built-in radio as a WPA2 access point in one network, DHCP server, NAT and firewall with `npf` |
| **Web interface** | Live traffic map and graph, traffic per device, settings for everything below. In Greek, password protected, several themes |
| **Devices** | Names and kind (normal / IoT), fixed addresses, block, speed limit per device |
| **DNS** | Own forwarder with block lists (60,000 names in 3 MB of memory), a choice of servers, `.lan` names for the devices |
| **VPN** | WireGuard client for the whole LAN |
| **Technician tools** | Ping, traceroute, port check, DNS, device sweep, "who gives DHCP", LLDP/CDP, VLAN, Wake-on-LAN, packet capture for Wireshark, port mirroring, one-button check with a report |
| **Smart home** | Sends its state over MQTT, with Home Assistant discovery |
| **Settings** | Kept in flash, in an area no stock partition uses; backup and restore as one file |

What has been tested on the router and what only against sample data is
listed in [docs/status.md](docs/status.md).

## Screenshots

| | |
|---|---|
| ![Devices](images/ui-devices.jpg) **Devices.** Name, kind, traffic, fixed addresses, speed limits. | ![Tools](images/ui-tools.jpg) **Tools.** Everything runs on the router, so it shows the network from there. |
| ![Internet and ports](images/ui-internet.jpg) **Internet and ports.** WAN port, second Internet connection, WireGuard, port forwarding. | ![DNS and filter](images/ui-dns.jpg) **DNS and filter.** Servers, block lists, own names. |
| ![Wi-Fi](images/ui-wifi.jpg) **Wi-Fi.** Access point, or client of another network. | |

The screenshots use sample data (`tools/dashboard_mock.py`).

## Performance

Measured on the router over its own Wi-Fi with a phone next to it, WPA2,
against a speed test served from the wired side (`tools/wifispeed.py`):

| | Download | Upload |
|---|---|---|
| CCMP in software | 5.0 Mbit/s | 2.9 Mbit/s |
| CCMP in the chip | **12.7 Mbit/s** | **14.5 Mbit/s** |
| UDP, one direction | 21.6 Mbit/s | |

The last line is close to what 802.11g can carry, at about half the CPU.

## Hardware support

| Works | Driver | Notes |
|---|---|---|
| Serial console, DDB | `bcmuart` | Broadcom's own UART, 115200 8N1 |
| Timer, interrupts | board code | one of the two hardware threads is used |
| Ethernet, 4-port switch | `bcmeth` | port VLANs for LAN / WAN / second LAN, mirroring, pass-through groups |
| SPI NAND flash | `bcmnand` | reads everything; writes only the settings area, and slot 1 after a switch is set |
| PCIe | `bcmpcie` | root complex for the Wi-Fi chip |
| Built-in Wi-Fi BCM43217 | `bnw` | station, monitor and access point, 802.11g, CCMP in the chip; PHY code from Linux b43 |

| Missing | |
|---|---|
| VDSL / ADSL | closed vendor firmware |
| Telephone ports | not attempted |
| 802.11n | [works, about 25 Mb/s](docs/wifi-11n.md), 46 to 49 Mb/s with A-MPDU transmission (`hw.bnw0.ampdutx=32`) |
| USB | not attempted; the board has no known connector |
| Second CPU thread | parked |

## How it fits together

```
CFE (stock boot loader, never written)
 ├── slot 0   stock firmware (Linux 3.4.11), never written: the way back
 │             └── insmod spkboot.ko ── NetBSD from RAM      (works)
 └── slot 1   first stage + NetBSD, LZMA packed              (in progress)
unused tail   blocks 896/897: settings of the web interface
```

NetBSD is one 12 MB image: the kernel with its root file system in a 7.5 MB
memory disk. Nothing outside the router is needed. More in
[docs/boot-chain.md](docs/boot-chain.md).

## Repository layout

| Path | What it is |
|---|---|
| [`netbsd/`](netbsd/) | Patches against NetBSD `netbsd-11`: CPU support, board port, drivers, router userland and web interface |
| [`build/`](build/) | `build-all.sh`: toolchain, kernel, memory disk and loader in one go; Dockerfile |
| [`loader/`](loader/) | `spkboot`, which starts NetBSD from the stock Linux |
| [`loader/stage1/`](loader/stage1/) | `spboot1`, the first stage CFE starts from flash, and `mkslot.py`, which builds and checks slot images |
| [`tools/`](tools/) | Serial console, TFTP server, boot script, dashboard with sample data, Wi-Fi speed test, microcode disassembler |
| [`docs/`](docs/) | Hardware, boot chain, building, installing, recovery, status, and the full bring-up log |
| [`router-cases/`](router-cases/) | Profiles for the mapping tool |

The NetBSD changes are commits on the branch
[`speedport-bcm63381`](https://github.com/Gyuri1999/src/tree/speedport-bcm63381)
of the fork `Gyuri1999/src`.

## Quick start

```sh
WORK=/path/to/case-sensitive/dir sh build/build-all.sh   # docs/building.md
```

then start it on the router from RAM: [docs/installing.md](docs/installing.md).
A power cycle brings the stock firmware back.

## What was hard

- **Wi-Fi.** No BSD had a driver for this chip. `bnw` is new for the MAC, DMA
  and `net80211` parts and uses the N-PHY code of Linux b43 behind a small
  compatibility layer. The access point went deaf until the driver emptied a
  power-management queue in the microcode that nothing documents.
- **Two threads, one interrupt.** On the BMIPS4350 the soft interrupt SW0
  goes to the *other* hardware thread. Probing it was harmless after Linux,
  but after CFE it woke a thread sleeping in memory NetBSD had overwritten,
  and the system froze a fixed time later, somewhere else in each build.
- **What Linux leaves behind.** CFE hands over with the switch, PCIe and USB
  without power, the PCIe core in reset and the flash without ECC. Each of
  these had worked for weeks because the stock Linux had set it up.

## Hardware facts

The full table is in [docs/hardware-map.md](docs/hardware-map.md).

| | |
|---|---|
| Board | `963381REF2` |
| SoC | Broadcom BCM63381B0 |
| CPU | BMIPS4350 V8.1, MIPS32 big-endian, 2 threads, 600 MHz |
| RAM / flash | 128 MB / 128 MB SPI NAND (Winbond W25N01GV) |
| Wi-Fi | BCM43217 on PCIe (`14e4:a8db`), 2.4 GHz |
| UART | Broadcom BCM63xx type at `0x10000280` |
| Boot loader | CFE `1.0.38-116.118` |
| Stock firmware | Linux 3.4.11-rt19, BusyBox 1.17.2 |

## Safety

- **A wrong flash write can brick the router.** CFE and slot 0 must never be
  written. Take a full flash backup first and keep it private: it holds your
  Wi-Fi keys and provider credentials.
- Starting from RAM is the safe way to try this. NetBSD then writes only its
  own settings, in blocks 896 and 897.
- This is experimental software for one board revision, used at your own risk.

## License

New code in this repository is under the BSD 2-Clause license, see
[LICENSE](LICENSE). The files under `netbsd/patches/` change NetBSD sources
and carry the licenses of the files they modify; the b43 PHY code is
**GPL-2.0**, so a kernel built with `bnw` is covered by the GPL as a whole.

No vendor firmware or binaries are included. The Wi-Fi microcode has to be
cut from Broadcom's driver by whoever builds the image
([docs/building.md](docs/building.md)).

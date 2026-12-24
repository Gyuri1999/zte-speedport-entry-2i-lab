# Status and open problems

State of 7 December 2026, kernel #77, branch commit `f2d3ed2f3`. The full
log with every build is in [netbsd-router-roadmap.md](netbsd-router-roadmap.md).

## Two ways to start, two states

| | From the stock Linux (RAM) | From flash, by CFE |
|---|---|---|
| Boot to the shell | works | works (#70, #71, #76) |
| Settings from flash | work | work (#76) |
| Ethernet link | works | comes up by itself (#76) |
| Ethernet traffic | works | **none**: the switch counts frames in, forwards none |
| Wi-Fi | works | **off**: a likely fix is in #77, not tested |
| Reboot | works | works |

## Open: Ethernet after CFE

Known so far:

- The switch has power, the links are up and the receive counters rise, but
  no frame goes to another port or to the CPU. Frames the CPU sends are
  counted as received by the switch and do not leave.
- The switch and DMA registers looked at so far have the same values as in
  the working state.
- Of the SoC registers compared, the EPHY DLL bypass (`0x100050a8` bit 1) was
  the one that brought the links up. `bcmeth` sets it now.
- The switch configuration pages 0–5, 0x10, 0x30–0x32, 0x34 and 0x40 were
  read in the bad state. Next step: read the same pages when started from
  RAM and compare.

## Open: Wi-Fi after CFE

- The PCIe bridge setup works: link up, chip found and given its address.
- `bnw` wrote the chip's second register window to PCI configuration `0x84`.
  The right register is `0xac`. It had worked only because Linux had left
  `0xac` at the right value. Corrected in #77, not yet run on the router.

## Tested on the router

Started from RAM: routing and NAT, DHCP server, DNS forwarder and block list,
access point with WPA2, rate control, power save, Wi-Fi as Internet source,
two Internet connections at once, port mirroring to the router, per-device
block and speed limit, isolation, port forwarding rules, fixed addresses, the
technician tools, settings in flash across a power cycle.

## Not fully tested

- WireGuard: only with made-up keys, never against a real server.
- MQTT: reached a real broker, which refused the credentials; nothing has
  been published yet.
- Pass-through port group with a real second router.
- Loading a block list from a browser into the real router.

## Before permanent use

1. Ethernet and Wi-Fi when started by CFE.
2. Remove the bring-up aids: `BOOT_MARKS`, the register peek and poke sysctls,
   the register dump in `bnw`.
3. Update from the web interface.
4. Factory reset, clock from NTP, watchdog, bad-block handling.

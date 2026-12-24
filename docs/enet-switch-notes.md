# BCM63381 Ethernet and switch: facts for the NetBSD driver

Sources:
- GPL tree `references/tplink-w9970-gpl/.../bcmdrivers/opensource/net/enet/impl5`,
  which is partial: the DMA, switch, MDIO and PHY code is missing.
- `63381_map_part.h` (MP).
- Disassembly of the router's own `references/zte-runtime/bcm_enet.ko`
  (objdump, 2026-12-05).
- The stock kernel config (`logs/kernel-config-3.4.11-rt19.gz`).

The stock build runs without FAP, Runner, FPM, GMAC or an external switch.
It uses `CONFIG_BCM_PKTDMA=y` with 1 RX and 1 TX DMA channel.

## Register blocks (physical)

| Block | Address | Notes |
|---|---|---|
| Robo switch | `0x10080000` | reg = base + (page << 8) + reg, native big-endian, 8/16/32-bit (`ethsw_wreg`) |
| Switch iuDMA | `0x10088000` | ctrl `+0x000`; chcfg[n] `+0x200+n*0x10` (cfg/intStat/intMask/maxBurst); stram[n] `+0x400+n*0x10` (baseDescPtr/state/len_status/bufptr) |
| MISC (EPHY control) | `0x10005080` | RoboswCtrl `0x94`, EphyPhyAd `0x98`, EphyPwrMgnt `0x9c`, EphyResetCtrl `0xa0` |

DMA channels: RX = channel 0, TX = channel 1 (Linux: "Ch:0", IRQ 23).
Descriptor: 8 bytes, word0 = (length << 16) | status, word1 = buffer physical address.
Status bits: OWN `0x8000`, EOP `0x4000`, SOP `0x2000`, WRAP `0x1000`, APPEND_CRC `0x0100`.
RX length includes the FCS. Linux keeps descriptors uncached (KSEG1), after a
`cache 0x15` (writeback-invalidate) over them (`bcmPktDma_EthAllocRxBds`).

TX status as the stock driver builds it (`bcm_enet.ko` 0x75c-0x774):
`OWN|SOP|EOP|APPEND_BRCM_TAG 0x0200|APPEND_CRC | (prio & 3) << 10 | (1 << port)`.
RX status bits 9:8 are the source switch port (seen on the board: 0x6000 from
port 0, 0x6300 from port 3); bits 7:0 are 0 on RX. TX bits 7:0 are the destination port map: without `0x0200` and a port bit the
switch (managed mode) drops the frame. Frames are padded to 60 bytes.

The kernel's iuDMA helpers (`bcmPktDma_Eth*_Iudma`, vmlinux 0x8022b720..)
never touch the flow-control/BUFALLOC registers (`+0x04..+0x0c`); RX enable is
`cfg |= 1`.

Interrupt bits (controller bit = Linux IRQ - 8):

| Source | Controller bit |
|---|---|
| RX DMA 0 | 15 (low word `0x00008000`) |
| TX DMA 0 | 19 |
| ENETSW_SYS | 14 |
| EPHY | 49 |

## robosw_init (disassembled, 63381 path)

1. `RoboswCtrl |= 0x9000` (HW_FWDG_EN | MII_DUMB_FWDG_EN).
2. `pmc_switch_power_up()`: an empty stub on this build. **No PMC needed.**
3. If `*(0x10000208) & 1`, clear that bit.
4. EPHY reset pulses on `EphyResetCtrl` (`0x100050a0`):
   - `|= 0x10`, then `&= ~0x10`
   - `|= 0x1f`, then `= 0`
   - `EphyPwrMgnt = 0x00318c60`, then `= 0`
   - `EphyResetCtrl |= 0x10`, then `= 0`
   - Short `msleep`s in between.
5. `ephy_adjust_afe(phy)` for phy = (`EphyPhyAd` & 0x1f) .. +3.
6. `port_traffic_ctrl[0..4] = 3` (RX and TX disabled for now).

## bcmeapi_ethsw_init_hw (page, reg, value)

1. Ports 0..7: `p0[p] = portmap bit set ? 0 : 3`. IMP: `p0[8] = 0`.
2. `p0[0x64] |= 0x80`. Then `|= 0x01`, plus `|= 0x02` if the port flags have bit 3.
3. `p0[0x0b] |= 0x03` (switch mode: forwarding on, managed).
4. `p0[0x08] = 0xbc` (IMP traffic control).
5. `p2[0x00] = 0x8a` (global management: IMP port enable).
6. `p0[0xa8] |= 0x200` (32-bit, iudma_ctrl). Bit `0x1000` must be set too, and
   `p0[0x0e] = 0x8b` (CPU port link forced up); see [status.md](status.md).
7. `p34[0x07] = 0`.
8. `p30[0x80] = 0x14`; `p30[0x81..0x84]` = 4 bytes from `.rodata`; `p30[0x02] = 0` (16-bit). QoS.
9. `pA[0x0e] = 31`, then per queue pA[0x10..0x16 step 2 (+8k)] =
   29, 45, 61, 160, 208, 255 (16-bit). Flow-control thresholds.
10. `p0[0x21] = 0xc1` (port forward control).
11. `p0[0x32] = p0[0x34] = p0[0x36] = 0x100` (16-bit).
12. `p0[0xac] = 0x688` (32-bit, rxfilt_ctrl).
13. `p0[0x28] = 0x00800100` (32-bit).
14. WAN-over-Ethernet portmap, EEE init.
15. `p0[0x88] = 2` (fast aging).
16. `p40[0x08] = 0x800` (16-bit).
17. `ephy_adjust_afe` again for the 4 PHYs.

## ethsw_set_mac_hw (port link state)

`p0[0x58 + port]` = `0x40` (override) | link `0x01` | full duplex `0x02` |
100M `0x04` | 1000M `0x08`. On link down, read the register and clear bit 0.

## MDIO (ethsw_phy_rw_reg)

- `p0[0xb0]` (32-bit): write 0 first, then the command.
- Command: (write ? `0x80000000` | data : `0x40000000`) | phy << 25 |
  reg << 20 | (external ? `0x10000` : 0).
- Then `msleep(1)` and poll until the register reads back the command.
- Read data is in `p0[0xb4]`.
- Internal PHY addresses are 1..4, from `EphyPhyAd`.

## Still to find

- iuDMA setup (`bcmPktDma_EthRxEnable_Iudma`, `..._TxEnable_Iudma`,
  `..._GetRxBds`) lives in the kernel itself, in `references/zte-runtime/zte-vmlinux.bin`.
- The `ephy_adjust_afe` values (`bcm_enet.ko`, 0x20a54, 146 lines).
- The 4 QoS bytes in `.rodata+3000` (only needed for QoS).
- Physical jack order for switch ports 0..3.

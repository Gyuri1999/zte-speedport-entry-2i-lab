# Starting NetBSD on the router

Have the serial console connected ([hardware-map.md](hardware-map.md)):
115200 8N1, 3.3 V, VCC not connected.

## From RAM (nothing to install)

This is the way to use it today. The PC is `192.168.1.2` on a LAN port, the
stock firmware is running and its telnet is open.

1. Serial console, in its own terminal:

```sh
python3 tools/serial_term.py /dev/cu.YOUR-ADAPTER logs/cfe-abort-test.txt
```

2. TFTP server with the two files, in another terminal:

```sh
mkdir -p tftp/out && cp loader/tftp/spkboot.ko loader/go.sh tftp/out/
python3 tools/bench_tftpd.py 192.168.1.2 6969 tftp
```

3. Start NetBSD:

```sh
python3 tools/boot_netbsd.py
```

It asks for the telnet password and does not store it. The web interface is
at `http://192.168.1.1/`; the first visit sets its password. A power cycle
brings the stock firmware back.

## From flash (in progress)

**Not for permanent use yet:** Ethernet and Wi-Fi reception work since kernel
#82, but access point and routing have not been tried in this state
([status.md](status.md)). These are the steps used for development. They
write slot 1, and nothing else.

Before the first write:

- Take a full backup from a running NetBSD, `dd if=/dev/nand0 bs=131072`
  through `nc`, twice, and compare the two. Keep it private.
- Read [recovery.md](recovery.md).

With NetBSD running from RAM and `kernel.bin` and `head.bin` in the router's
`/tmp` (read them back and compare with the originals):

```sh
sysctl -w hw.bcmnand.slot1=1
b=288; while [ $b -le 311 ]; do sysctl -q -w hw.bcmnand.erase=$b || echo FAIL $b; b=$((b+1)); done
dd if=/tmp/kernel.bin of=/dev/nand0 bs=2048 seek=18432 count=1536
```

Read blocks 288–311 back and compare. Only if they are identical, write the
head. From then on CFE starts slot 1:

```sh
sysctl -q -w hw.bcmnand.erase=425
dd if=/tmp/head.bin of=/dev/nand0 bs=2048 seek=27200 count=64
```

Read block 425 back, compare, `reboot`. The order matters: with the head
missing, CFE ignores slot 1 and starts the stock firmware.

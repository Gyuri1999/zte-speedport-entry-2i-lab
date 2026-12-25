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

**Not for permanent use yet:** the network works since kernel #82, but a run
of many hours is still being tested ([status.md](status.md)). These are the
steps for the first installation. They write slot 1, and nothing else. From
#83 on, the web interface does it ([Updating](#updating)).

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

## Updating

For a router that already runs #83 or later. Slot 1 was
written this way from the console; the page did it on the real router for the first time with #102
([status.md](status.md) says what was tested).

1. Build the file: `STEPS="kernel ramdisk loader update"`, see
   [build/README.md](../build/README.md). With the Wi-Fi firmware in it, the
   file is for your own router only; do not pass it on.
2. Web interface → Ρυθμίσεις → Αναβάθμιση: choose the `.spfw` file, press
   «Έλεγχος αρχείου», compare the version, press «Εγκατάσταση και
   επανεκκίνηση». It takes about two minutes. Keep the power on.

What the router does:

1. checks the file: sums, board, and that it unpacks to a system CFE can start;
2. reads the stock firmware in slot 0 and checks its CRCs, so that there is a
   way back;
3. looks for bad blocks where it will write;
4. erases the version head of slot 1 (block 425);
5. writes the system and reads every block back;
6. writes the new head, and the page restarts the router.

Settings are in other blocks and stay. If the power goes between 4 and 6, CFE
starts the stock firmware; start NetBSD from RAM as above and update again. If
an error is shown instead, the running system goes on: leave the power on and
try again.

The sums find damage. They are not a signature: anybody with the password of
the web interface can install any system.

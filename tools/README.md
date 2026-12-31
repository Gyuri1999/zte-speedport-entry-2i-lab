# Tools

Python 3; the serial tools need `pyserial`.

| Tool | |
|---|---|
| `boot_netbsd.py` | logs in to the stock firmware and starts NetBSD from RAM |
| `bench_tftpd.py` | TFTP server for the bench network |
| `serial_term.py`, `sercmd.py` | serial console with a log; type one command and print the answer |
| `serial_capture.py` | read-only serial capture |
| `return_to_stock.py` | types `stock` at the first stage's prompt ([recovery](../docs/recovery.md)) |
| `mkupdate.py` | makes the update file (`.spfw`) for the web interface; `build-all.sh`, step `update` |
| `test_spupdate.py` | tests the router's flash writer on the PC: damaged files, power cut at every step |
| `test_ht.py` | tests the 802.11n parts of the kernel on the PC: A-MSDU splitting, headers, A-MPDU reordering |
| `test_htrate.py` | runs the 802.11n rate control of the driver against made-up channels |
| `regdump.py` | saves the Ethernet switch registers and compares two states |
| `dashboard_mock.py` | the web interface with sample data, without a router |
| `wifispeed.py` | speed test served from the PC, for the Wi-Fi |
| `usage_sim.py` | uses the router like a computer at home for minutes or hours and logs what fails; with `-c` compares with a connection past the router |
| `esp32_screen/` | the state of the router on an ESP32 with a small OLED, and a test of the connection day and night with a log in its flash; `preview.py` draws its pages on the PC |
| `esp32c3_bridge/` | an ESP32-C3 as the serial adapter |
| `mkbroken.py` | a kernel that hangs, to try the return to the previous system |
| `esp32_wifi.py` | gives that ESP32 the Wi-Fi over the console, the passphrase is typed without being shown |
| `test_night.py` | the counting of that log |
| `test_dnsretry.py` | `spdnsd` asks again when queries get lost |
| `test_shsmall.py` | the scripts of the image use only what its small `sh` knows |
| `test_factory.py` | the label's record in flash, factory settings, the button |
| `test_twoslots.py` | two systems in slot 1: `spupdate` and the first stage on a file as the flash, and in qemu |
| `test_leds.py`, `test_fallback.py`, `test_lanroute.py` | LED states and LAN address, access point without an uplink, routes of the LAN |
| `dhcp_probe.py` | asks for a DHCP lease and shows the answer |
| `mk_bnw_sprom.py` | builds the Wi-Fi calibration file from your router's dumps |
| `b43_ucode_dasm.py` | disassembler for the Wi-Fi microcode |
| `netbsd_mapper*.py` | collect and summarize facts about a router ([lab notes](../docs/lab-notes.md)) |
| `derive_key_speedport.py`, `decode_backup_interactive.py` | decode your own stock settings backup |

#!/usr/bin/env python3
"""Tell the ESP32 on the console of the router which Wi-Fi to join.

    python3 tools/esp32_wifi.py NAME-OF-THE-WI-FI

Asks for the passphrase; it is not shown, not stored on this computer and does
not reach the router.  A program that logs the console and types what comes
into logs/serial.in must be running (tools/serial_term.py does that).
"""
import getpass, glob, os, sys, time

if len(sys.argv) != 2 or not 1 <= len(sys.argv[1].encode()) <= 32:
    sys.exit(__doc__)
LOGS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
pw = getpass.getpass("Κωδικός Wi-Fi για το %s (δεν φαίνεται όσο γράφεις): " % sys.argv[1])
if not 8 <= len(pw.encode()) <= 63 or any(ord(c) < 32 for c in pw):
    sys.exit("Ο κωδικός έχει 8 έως 63 χαρακτήρες. Δεν στάλθηκε τίποτα.")
log = max(glob.glob(LOGS + "/console-*.txt") + glob.glob(LOGS + "/cfe-abort-test.txt"), key=os.path.getmtime)
at = os.path.getsize(log)
try:
    f = os.open(LOGS + "/serial.in", os.O_WRONLY | os.O_NONBLOCK)
except OSError:
    sys.exit("Δεν τρέχει η καταγραφή της κονσόλας. Δεν στάλθηκε τίποτα.")
os.write(f, b"\1wifi\1" + sys.argv[1].encode() + b"\1" + pw.encode() + b"\4")
os.close(f)
for _ in range(40):
    time.sleep(0.25)
    with open(log, "rb") as d:
        d.seek(at)
        new = d.read()
    if b"[screen] Wi-Fi saved" in new:
        sys.exit("Αποθηκεύτηκε. Το ESP32 ξεκινά ξανά και συνδέεται σε περίπου μισό λεπτό.")
    if b"[screen] Wi-Fi not" in new:
        sys.exit("Το ESP32 δεν το δέχτηκε. Ξαναδοκίμασε.")
sys.exit("Το ESP32 δεν απάντησε. Είναι στο USB;")

#!/usr/bin/env python3
# Read-only serial capture: never writes to the port.
import serial, sys

port = sys.argv[1]
out = sys.argv[2]
ser = serial.Serial(port, 115200, bytesize=8, parity='N', stopbits=1,
                    timeout=1, rtscts=False, dsrdtr=False, xonxoff=False)
with open(out, "wb") as f:
    print(f"CAPTURING {port} at 115200 8-N-1 -> {out}", flush=True)
    while True:
        data = ser.read(4096)
        if data:
            f.write(data)
            f.flush()

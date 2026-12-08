#!/usr/bin/env python3
"""Derive this router's backup key and decode its original config locally."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import runpy
import sys


root = Path(__file__).resolve().parent.parent
helper = root / "tools" / "derive_key_speedport.py"
key_out = StringIO()
with redirect_stdout(key_out):
    runpy.run_path(str(helper), run_name="__main__")
key = key_out.getvalue().strip()
if len(key) != 16:
    raise SystemExit("Key derivation did not return a 16-character key.")

sensitive = root / "sensitive"
sensitive.mkdir(exist_ok=True)
(sensitive / "derived-key.txt").write_text(key + "\n")

utility = root / "tools" / "zte-config-utility"
decoder = utility / "examples" / "decode.py"
backup = root / "backup" / "original-router-backup.bin"
decoded = sensitive / "decrypted-original.xml"
sys.path.insert(0, str(utility))
sys.argv = [str(decoder), str(backup), str(decoded), "--key", key]
captured = StringIO()
with redirect_stdout(captured), redirect_stderr(captured):
    runpy.run_path(str(decoder), run_name="__main__")

if not decoded.is_file() or decoded.stat().st_size == 0:
    raise SystemExit("Decoder did not produce XML; decoder output was suppressed to protect the key.")
print("Decoded XML and derived key saved in the sensitive folder.")

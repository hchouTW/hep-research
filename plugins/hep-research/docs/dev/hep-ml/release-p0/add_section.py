"""Append the release check to VALIDATION.md. Usage: add_section.py VALIDATION SECTION NAME=VALUE ...   ({NAME} in SECTION becomes VALUE)"""
import re
import sys
from pathlib import Path

END = "\nPassing checks show software consistency, not physical validity.\n"
path, section = Path(sys.argv[1]), Path(sys.argv[2]).read_text(encoding="utf-8").strip("\n")
for name, value in (a.split("=", 1) for a in sys.argv[3:]):
    section = section.replace("{" + name + "}", value)
if left := re.findall(r"\{[A-Z]+\}|FILL", section):
    sys.exit(f"not replaced: {left}")
text = path.read_text(encoding="utf-8").rstrip("\n") + "\n"
if section.splitlines()[0] in text.splitlines():
    sys.exit("the section is there already")
path.write_text(text + "\n" + section + "\n" + END, encoding="utf-8")

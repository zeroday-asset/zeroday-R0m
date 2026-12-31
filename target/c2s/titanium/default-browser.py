#!/usr/bin/env python3
"""Set the initial browser-role configuration without replacing other defaults."""
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

PACKAGE = "io.github.jqssun.helium"
NAMES = ("config_defaultBrowser", "default_browser")
def patch(directory):
    count = {name: 0 for name in NAMES}
    for path in sorted(directory.glob("res/values*/*.xml")):
        text = path.read_text(encoding="utf-8")
        if not any(name in text for name in NAMES):
            continue
        original = text
        for name in NAMES:
            # Preserve attributes, comments, other resources and XML formatting.
            pattern = re.compile(
                r'(<string\b[^<>]*\bname\s*=\s*["\']' + name +
                r'["\'][^<>]*?)(?:\s*/>|>[^<]*</string\s*>)')
            text, n = pattern.subn(lambda m: m.group(1).rstrip() + ">" +
                                   PACKAGE + "</string>", text)
            if path.parent.name == "values":
                count[name] += n
        if text != original:
            ET.fromstring(text)
            path.write_text(text, encoding="utf-8")
    return count

root = Path(sys.argv[1])
framework = root / "system/framework/framework-res.apk"
if not framework.is_dir():
    raise SystemExit("Missing decoded framework-res")
counts = patch(framework)
if counts["config_defaultBrowser"] != 1:
    raise SystemExit(f"Unexpected Android default-browser resource layout: {counts}")
# Existing decoded framework-targeting product overlays may override the base.
for overlay in root.glob("*/overlay/framework-res*.apk"):
    if overlay.is_dir():
        patch(overlay)
print("Configured initial Android browser role: " + PACKAGE)

#!/usr/bin/env python3
"""Fetch the latest verified manager and the pinned companion packages."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

from ksu_manager import fetch_manager

output = Path(sys.argv[1]).resolve()
manifest = json.loads((Path(__file__).parent / 'companions.json').read_text())
manager = fetch_manager(output)
for item in manifest:
    target = output / item['name']
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(['curl', '--fail', '--location', '--silent', '--show-error',
                    '--retry', '3', '--max-time', '300', item['url'], '-o', str(target)], check=True)
    actual = hashlib.file_digest(target.open('rb'), 'sha256').hexdigest()
    if actual != item['sha256']:
        raise SystemExit(f"Checksum mismatch for {target.name}: {actual}")
    if target.suffix == '.zip':
        with zipfile.ZipFile(target) as archive:
            if archive.testzip() is not None:
                raise SystemExit(f'Corrupt ZIP: {target.name}')
    print(f'Verified companion: {target.name}', flush=True)
(output / 'companion-sources.json').write_text(json.dumps([manager, *manifest], indent=2) + '\n')

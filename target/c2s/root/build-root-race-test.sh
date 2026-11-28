#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Reuse the baseline build verbatim except for this isolated source correction.
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cp "$here/build-kernel.sh" "$here/kernelsu-susfs.patch" "$here/selinux-hook-race.patch" "$here/test-hook-installation.py" "$tmp/"
python3 - "$tmp/build-kernel.sh" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]); s=p.read_text()
needle='git -C KernelSU-Next apply "$source_dir/kernelsu-susfs.patch"'
assert s.count(needle)==1
s=s.replace(needle,needle+'\ngit -C KernelSU-Next apply --check "$source_dir/selinux-hook-race.patch"\ngit -C KernelSU-Next apply "$source_dir/selinux-hook-race.patch"\npython3 "$source_dir/test-hook-installation.py" KernelSU-Next')
s=s.replace('c81cdf51-c2s-susfs','c81cdf51-c2s-race1')
s += '\ninstall -m 0644 out/vmlinux "$output_dir/vmlinux"\ninstall -m 0644 out/System.map "$output_dir/System.map"\n'
p.write_text(s)
PY
bash "$tmp/build-kernel.sh" "$1"
cp "$here/selinux-hook-race.patch" "$1/"
printf '\nCandidate: serialize SELinux-hide hook installation; not device validated.\nboot.img is a raw kernel build output, not the finalized ROM partition image.\n' >> "$1/kernel-sources.txt"

# ArtisanROM c2s — persistent local build environment

This is a **local-only** development lane based on the personal branch, stock
Google services and extended kernel. Do not start ROM compilation without the
owner's explicit approval. Nothing here triggers Actions or publishes releases.
The separate baseline remains unchanged.

## Host

Recommended: native Ubuntu 24.04 x86_64 or a full Linux VM, **150+ GiB free**
on a dedicated ext4/Btrfs/XFS SSD, 16+ GiB RAM, normal build user with sudo,
loop devices, FUSE, and network access to upstream firmware and project sites.
The previous successful Actions runner started with 95 GiB free. The local
workflow conservatively requires 100 GiB free for initial staging and 35 GiB
free once both extracted firmware trees exist. These are planning thresholds,
not measured peak consumption of this new host. More space is recommended for
multiple outputs. Do not allocate this on a nearly-full live server disk.

The ChatGPT scratch executor had 18 GiB free and no sudo/usable loop or FUSE.
It can prepare source and small inputs but is not the ROM build host.
A privilege-restricted container is not equivalent to a full Linux VM.

## 1. Set up host — no ROM compilation

Clone this branch onto the dedicated build disk. Keep all caching under that
checkout's ignored `out/`. Do not run cleanup commands on it. Use a terminal
multiplexer (tmux) or other monitored local session for long jobs.

```sh
git clone --branch c2s-local-build https://github.com/zeroday-asset/zeroday-R0m.git
cd zeroday-R0m
bash target/c2s/local-build/run.sh doctor
bash target/c2s/local-build/run.sh install-deps --confirm-install
sudo -v
bash target/c2s/local-build/run.sh doctor
```

Install-deps changes the host package set only, and attempts to load loop, FUSE,
EROFS and F2FS modules. It doesn't enable remote access, alter sudoers, add
mounts or allocate swap. A compatible recent Rust toolchain is needed for
samloader-rs if the distribution's Cargo is too old.

## 2. Prepare inputs — still no ROM compilation

Download the saved `N986B-extended-kernel-inputs-9004adf7.zip` checkpoint or
download it yourself from the prior successful GitHub workflow:
https://github.com/zeroday-asset/zeroday-R0m/actions/runs/51939214505/artifacts/17909323520

```sh
sudo -v
bash target/c2s/local-build/run.sh prepare /absolute/path/to/N986B-extended-kernel-inputs-9004adf7.zip
```

If the ZIP isn't supplied, the script uses the host's authenticated `gh`
CLI to fetch the existing artifact. Do not paste tokens into chat or source.
The original archive SHA-256 and all four file sizes are pinned. Source tree
identity, extended profile, driver UAPI 5 and SUSFS configuration must match.

Prepare fetches the same signed KernelSU Next v3.4.2 (33355) manager used in
the prior successful build, plus the existing pinned recovery/module
companions. ViPER app and driver are locked to the tested 2.1.2 pair. The
official signed ARM64 Titanium and Termux-Ghostty assets and ViPER preset pack
are cached by SHA-256. This avoids the earlier failing latest-release API
lookup. Firmware revisions are locked to the previous successful build.

Prepare also compiles **host tooling only** (if it is missing) and downloads
and unpacks firmware once. The wrapper refuses mismatched cached firmware
versions rather than overwriting them or jumping to today's latest versions.

## 3. Explicitly approved ROM build (do not run during setup)

```sh
bash target/c2s/local-build/run.sh build --confirm-build
```

The build must reuse the prior kernel and prepared firmware; it never invokes
the kernel compiler. It reuses valid built host tools, cached APK inputs,
firmware extraction trees and the repository's existing APK/JAR cache. In
this version the working filesystem tree and complete signed recovery ZIP
still have to be regenerated; no risky patching of the previous flashable
ZIP or changing AVB signatures is attempted. There may still be upstream
downloads elsewhere in the ROM mods; not a fully offline build.

The build preserves its log and the completed recovery ZIP. Once compilation
succeeds, the package stage copies recovery/root/audio companions, verifies
the actual boot geometry, AVB and ZIP integrity, writes SHA256SUMS and records
the source commit and locked inputs. If packaging fails after ROM creation,
run `bash target/c2s/local-build/run.sh package` to retry without compiling.
It does not automatically retry a failed compiler or discard cached inputs.

## 4. Delivery is separate

The result is in `dist/local-<commit>-<ROM name>/01-ROM/`. Only the inner
ArtisanROM ZIP is flashed. Keep the recovery and restore-boot files nearby.
No release or upload is created by the scripts. Once the owner approves,
the exact signed ZIP and matching checksum may be distributed via a private
file host or a GitHub prerelease (large assets may need split download parts
with an explicit reassembly/checksum step). Never flash individual parts.

## Remaining verification

Scripts are syntax/preflight checked and the actual prior kernel ZIP is verified.
A suitable full build host must still be provisioned; no new ROM or host tools
were compiled in ChatGPT scratch. Verify device behavior only after approval
and successful packaging. Other requested apps and their on-device updating
are not added by this infrastructure change.

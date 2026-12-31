# Termux Ghostty — personal c2s prerelease

The personal ArtisanROM build preinstalls Termux Ghostty v4.13.1, the
developer's signed ARM64 release, as an ordinary system app. No privileged
permissions or platform re-signing are added. Other c2s branches are unchanged.

- Upstream: https://github.com/mrndstvndv/termux-ghostty
- Release: https://github.com/mrndstvndv/termux-ghostty/releases/tag/v4.13.1
- APK: termux_4.13.1_arm64-v8a.apk
- SHA-256: f83ad2ee06440cdc22b5f287ec10f2e11b0eba2cf3b8e30aa525c724c5a9abdf
- Signing certificate SHA-256: f24803772e2d722d9074c00e445968014325598b4eda03bada0c6bb7889a05fd

CI verifies the APK signature, certificate, package name, ABI, version and
digest before staging. No Ecto APK or alternate Termux distribution is included.
Future releases from this repository must retain the compatible signing key.
Automatic on-device updates are not implemented by this change.

Manual workflow: select c2s-personal, extended, stock (unless testing microG).
Local build: set C2S_TERMUX_GHOSTTY=1 before invoking make_rom.sh.

Back up existing Termux home/prefix and plugin data before switching forks.
The package ID is com.termux, so other forks and official Termux builds can
conflict if their certificates differ. Do not delete data without a backup.
Test first-run bootstrap, pkg update, pkg install android-tools, pkg install
root-repo, adb/fastboot version commands, and explicit KernelSU root grant.
Check plugins separately. System-app bootstrap and on-device behavior are not
yet validated. If incompatible, disable the system app and use the recovery
reference or rebuild without C2S_TERMUX_GHOSTTY.

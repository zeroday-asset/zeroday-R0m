# N986B test builds

This branch packages ArtisanROM Aether v4.0.2 for SM-N986B/DS with the pinned
Artisan kernel, KernelSU Next, and compiled SUSFS. GitHub Actions builds the ROM
and kernel from public source. The boot image is verified at 61,865,984 bytes.

The [kernel profiles](../root/README.md) share the SU Log repair. Check
`kernel-sources.txt` to identify a build. Push builds on `c2s-baseline` and
`c2s-artisan-sulog` use the baseline. The `c2s-extended` branch selects the
extended configuration. Manual runs also offer both options.

The download bundle contains the ROM, the unchanged official Artisan c2s
TWRP/vbmeta Odin package, the KernelSU Next manager, the upstream SUSFS module,
the optional KPatch-Next KPM add-on, pre-KPM boot/dtbo restore images, source
records and checksums. The recovery and module versions remain pinned.

Each bundle resolves the latest [stable KernelSU Next manager](https://github.com/KernelSU-Next/KernelSU-Next/releases/latest)
before checking the kernel cache. The fetcher selects the standard release APK,
checks the published SHA-256, verifies the driver's trusted v2 signing certificate,
and checks the Android package, version and minimum SDK. It also compares
the manager release's UAPI header against the selected driver's interface.
A mismatch stops packaging before a manager can be paired with the wrong
driver. Missing or ambiguous
assets and failed checks stop the build. The download uses a fixed local name
`03-Root/KernelSU_Next-release.apk`. See `companion-sources.json` for its exact
version, build number, URL and hashes. Updating the bundled APK does not install
an app on the phone or change the kernel driver revision.

KPM is an optional post-boot add-on, not an already activated kernel feature.
Phone boot, SUSFS behavior and KPM loading still require a device test.
This unofficial ROM uses test signing keys and omits official OTA updates.

Read [START-HERE.txt](../baseline/START-HERE.txt) before flashing.
The outer GitHub artifact ZIP is a download bundle, not a recovery-flashable ZIP.
The ROM ZIP inside its 01-ROM directory already includes our kernel.

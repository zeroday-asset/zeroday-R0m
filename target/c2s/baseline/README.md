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

## Quiet media with loud system sounds

The c2s ROM bundles ViPER4Android RE. Its build script registers the effect
only in the primary vendor effects XML, falling back to the Samsung vendor
XML if the primary file is absent. A kernel-only update leaves these files
unchanged. A separate ViPER module can still modify them at boot.

For a playback comparison, turn Media down and keep the phone away from
your ear. Switch off ViPER Master for the speaker and replay the same local
clip, increasing Media gradually. If it stays quiet and a separate ViPER
module is enabled, disable just that module, reboot, and repeat with Master
still off. The bundled driver remains available after disabling the module.
The duplicate effect warning alone does not establish a loss of volume.

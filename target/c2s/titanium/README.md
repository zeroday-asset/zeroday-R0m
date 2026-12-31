# Titanium default browser — personal c2s prerelease

The personal build includes the developer-signed standalone ARM64 Titanium
Browser (formerly Helium), package io.github.jqssun.helium, version
159.0.8154.112. Its signed APK is around 340 MB and is not re-signed. Native
libraries remain in the uncompressed APK as intended by its manifest.

The initial Android browser role is configured through framework-res's
config_defaultBrowser and the legacy default_browser where present. Existing
browser apps, user-selected defaults on dirty upgrades, and System WebView
are not removed or forcibly reset. Fresh-install role and Samsung setup
wizard behavior must be tested on the phone: Settings > Apps > Choose default
apps > Browser app should show Titanium; open an HTTPS link to verify.

Upstream: https://github.com/jqssun/android-titanium-browser
Release: https://github.com/jqssun/android-titanium-browser/releases/tag/v159.0.8154.112
SHA-256: aeb5a4f3a9bca065c8361025d50a431add161dba0884ddd4178a17e062213587
Signer SHA-256: 095540494d53f48ca051bc86c392c46edb29725da5592bd8af3c3d027b3166bb

Use c2s-personal workflow, extended/stock. Local builds can opt in using
C2S_TITANIUM=1. No Privileged permissions are added.
uBlock Origin is not enabled; its optional disabled-by-default bundling
and automatic on-device updates are still separate work.

# Experimental microG build for the Exynos Note20 Ultra

Use the manual N986B workflow and select microg under Services. Local builds
can set C2S_SERVICES=microg. Stock remains the default. Do not flash this
over a Google installation. The replacement APKs have different signing
keys and the old updates can persist in data. Back up before any clean
installation. No migration or data wipe is automated here.

The build stages official microG Services and Companion from v0.3.19.252432
and the GsfProxy APK from microG Installer Revived 4.2.0-0. It uses ordinary
system app locations, without installing the Magisk module or its privileged
permission lists. The installer warns against use over Google services.
No package signature changes are included. Samsung policy may still grant
permissions by package name. Check microG Self-Check before relying on apps.
Some checks and apps requiring genuine Play services may fail.

The package list in apply.sh removes selected Google services and apps.
WebView, networking, eSIM, Samsung setup and other platform packages remain.
This build cannot guarantee zero Google traffic. Device registration,
cloud messaging and sign-in can contact Google. Companion provides no
Play Store downloads. Neither build implements GrapheneOS sandboxed Play.

Before daily use, validate setup, calls, mobile data, location, notifications,
app installs, and your required apps on a spare device.

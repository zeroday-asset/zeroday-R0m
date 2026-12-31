# c2s personal debloat option

Opt in using C2S_PERSONAL_DEBLOAT=1 for a personal build. This option is
disabled by default. It runs after ROM mods and service selection, scans
standalone APK groups by manifest package ID, deletes only entire groups
consisting of the same requested package, and records the resulting plan
in /system/etc/artisan-personal-debloat.json. Bundled APEX payloads and shared
APK groups are not changed. Unknown or missing packages are reported rather
than counted as removed. SwiftKey is retained if no alternate system IME is
identified. Existing ROM debloat remains independent.

This personal profile deliberately removes Samsung emergency sharing/SOS
and the Google wireless alert receiver if independently removable. This can
disable SOS shortcuts and emergency alerts (including local severe weather,
missing person and national emergency alerts). This is a conscious personal
opt-out and not a recommended public default. No changes are made to core
telephony, dialer, cell broadcast service or APEX contents; emergency calling
and cellular functionality are nevertheless unverified on the modified ROM.
Do not test emergency calling by dialing real emergency services. The
Android alert receiver may be packaged inside an APEX, in which case it is
retained. AdServices, Health Connect controller, and GOS are retained pending
target-specific dependency and thermal tests. No changes to thermal hardware
protection or SELinux policy are made.

Tests: python3 -m unittest discover -s target/c2s/personal-debloat -p 'test_*.py'

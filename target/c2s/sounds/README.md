# Artisan c2s extended sound library

Opt-in via C2S_SOUND_LIBRARY=1 (on by default on this test branch). Existing
Samsung media, sound defaults, system UI mappings and sound files are unchanged.
The build adds selectable files to system/media/audio/{notifications,ringtones,alarms}.
The device must still validate visibility in the native sound picker.

Sources are individually pinned by Git commit, exact byte length and Git blob
hash. Only CC0 non-musical effects from the curated manifest are fetched.
Kenney and AKX effects form the main library; Plasma Mobile Doorbell is also
included. Generated ringtones and alarms are repetitions of one effect, not
musical arrangements. Exact decoded normalized PCM duplicates are removed.
All output uses 32 kHz mono Ogg Vorbis with human-readable title and controlled
peak level. The hard limit is 50 MiB including provenance; any larger output
fails before staging. No externally sourced device ringtone music or proprietary
OEM sounds are included. The source manifest is installed into
system/etc/artisan-sound-sources.json. Individual source paths and original
authors are recorded there.

Local test: python3 -m unittest discover -s target/c2s/sounds -p 'test_*.py'
Build-time FFmpeg and Python 3 are already provided in the N986B workflow.

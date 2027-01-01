#!/usr/bin/env bash
# Stage selectable tones, not the UI sounds used by Android's keyguard etc.
set -eo pipefail
# [build personal] keep personal prerelease workflow execution explicit
[[ "${TARGET_CODENAME:?}" == c2s && -d "${WORK_DIR:?}/system/system" ]]
source "$SRC_DIR/scripts/utils/common_utils.sh"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
python3 "$SRC_DIR/target/c2s/sounds/build.py" --output "$tmp/pack" --cache "${OUT_DIR:?}/c2s-sound-cache"
for category in notifications ringtones alarms; do
    dir="$WORK_DIR/system/system/media/audio/$category"
    mkdir -p "$dir"
    SET_METADATA system "${dir#"$WORK_DIR/system/"}" 0 0 755 u:object_r:system_file:s0
    for file in "$tmp/pack/$category/"*.ogg; do
        [[ -f "$file" ]]
        dest="$dir/${file##*/}"
        [[ ! -e "$dest" ]] || { echo "Sound collision: $dest" >&2; exit 1; }
        install -m644 "$file" "$dest"
        SET_METADATA system "${dest#"$WORK_DIR/system/"}" 0 0 644 u:object_r:system_file:s0
    done
done
notice="$WORK_DIR/system/system/etc/artisan-sound-sources.json"
[[ ! -e "$notice" ]]
install -m644 "$tmp/pack/SOURCES.json" "$notice"
SET_METADATA system "${notice#"$WORK_DIR/system/"}" 0 0 644 u:object_r:system_file:s0

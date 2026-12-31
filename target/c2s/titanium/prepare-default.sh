#!/usr/bin/env bash
# Set Android's initial browser role during the existing APK rebuild.
set -euo pipefail
[[ "${TARGET_CODENAME:?}" == c2s ]]
decoded="$APKTOOL_DIR/system/framework/framework-res.apk"
if [[ ! -d "$decoded" ]]; then
    "$SRC_DIR/scripts/apktool.sh" d system system/framework/framework-res.apk
fi
python3 "$SRC_DIR/target/c2s/titanium/default-browser.py" "$APKTOOL_DIR"

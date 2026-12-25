# https://github.com/likelikeslike/ViPERFX_RE/blob/dev/module/post-fs-data.sh
# https://github.com/likelikeslike/ViPERFX_RE/blob/dev/module/common/install.sh

LOG_STEP_IN "- Adding ViPER4Android-RE"

V4A_SOURCE="$SRC_DIR/unica/mods/v4a"
if [[ "$TARGET_CODENAME" == c2s ]]; then
    V4A_SOURCE="$OUT_DIR/target/c2s/viper"
    python3 "$SRC_DIR/target/c2s/baseline/viper.py" "$V4A_SOURCE" || return 1
fi

ADD_TO_WORK_DIR "$V4A_SOURCE" "vendor" "lib/soundfx/libv4a_re.so" 0 0 644 "u:object_r:vendor_file:s0"
ADD_TO_WORK_DIR "$V4A_SOURCE" "vendor" "lib64/soundfx/libv4a_re.so" 0 0 644 "u:object_r:vendor_file:s0"

if [[ "$TARGET_CODENAME" == c2s ]]; then
    # The c2s HAL also loads audio_effects_sec.xml. Registering in both
    # duplicates the UUID. Keep the vendor effect out of audioserver's
    # separate system effects configuration as well.
    CFGS=("$WORK_DIR/vendor/etc/audio_effects.xml")
    if [[ ! -f "${CFGS[0]}" ]]; then
        CFGS=("$WORK_DIR/vendor/etc/audio_effects_sec.xml")
    fi
    if [[ ! -f "${CFGS[0]}" ]] ||
            ! grep -qx '[[:space:]]*<libraries>[[:space:]]*' "${CFGS[0]}" ||
            ! grep -qx '[[:space:]]*<effects>[[:space:]]*' "${CFGS[0]}"; then
        LOGW "Skipping ViPER registration: no supported c2s vendor effects XML"
        LOG_STEP_OUT
        return 0
    fi
else
    # Same config search as upstream common/install.sh (/odm /system /vendor)
    CFGS_PATHS=("$WORK_DIR/system" "$WORK_DIR/vendor")
    [ -d "$WORK_DIR/odm" ] && CFGS_PATHS+=("$WORK_DIR/odm")
    mapfile -d '' -t CFGS < <(find "${CFGS_PATHS[@]}" -type f \( -name "*audio_effects*.conf" -o -name "*audio_effects*.xml" \) -print0)
fi

for f in "${CFGS[@]}"; do
    case "$f" in
        *.conf)
            sed -i "/v4a_standard_re {/,/}/d" "$f"
            sed -i "/v4a_re {/,/}/d" "$f"
            sed -i "s/^effects {/effects {\n  v4a_standard_re {\n    library v4a_re\n    uuid 90380da3-8536-4744-a6a3-5731970e640f\n  }/g" "$f"
            sed -i "s/^libraries {/libraries {\n  v4a_re {\n    path \/vendor\/lib\/soundfx\/libv4a_re.so\n  }/g" "$f"
            ;;
        *.xml) 
            sed -i "/v4a_standard_re/d" "$f"
            sed -i "/v4a_re/d" "$f"
            sed -i "/^[[:space:]]*<libraries>[[:space:]]*$/ a\        <library name=\"v4a_re\" path=\"libv4a_re.so\"\/>" "$f"
            sed -i "/^[[:space:]]*<effects>[[:space:]]*$/ a\        <effect name=\"v4a_standard_re\" library=\"v4a_re\" uuid=\"90380da3-8536-4744-a6a3-5731970e640f\"\/>" "$f"
            ;;
    esac
done


V4A_APK="https://github.com/likelikeslike/ViPER4Android/releases/download/2.1.0/ViPER4Android-2.1.0.apk"
APK_PATH="system/preload/Viper4AndroidFX-RE/com.llsl.viper4android==/base.apk"

if [[ "$TARGET_CODENAME" == c2s ]]; then
    install -Dm644 "$V4A_SOURCE/base.apk" "$WORK_DIR/system/$APK_PATH"
else
    DOWNLOAD_FILE "$V4A_APK" "$WORK_DIR/system/$APK_PATH"
fi

sed -i "/system\/preload/d" "$WORK_DIR/configs/fs_config-system"
sed -i "/system\/preload/d" "$WORK_DIR/configs/file_context-system"

while read -r i; do
    FILE="$(echo -n "$i"| sed "s.$WORK_DIR/system/..")"
    [ -d "$i" ] && echo "$FILE 0 0 755 capabilities=0x0" >> "$WORK_DIR/configs/fs_config-system"
    [ -f "$i" ] && echo "$FILE 0 0 644 capabilities=0x0" >> "$WORK_DIR/configs/fs_config-system"
    FILE="$(echo -n "$FILE" | sed 's/\./\\./g')"
    echo "/$FILE u:object_r:system_file:s0" >> "$WORK_DIR/configs/file_context-system"
done <<< "$(find "$WORK_DIR/system/system/preload")"

rm -f "$WORK_DIR/system/system/etc/vpl_apks_count_list.txt"
while read -r i; do
    FILE="$(echo "$i" | sed "s.$WORK_DIR/system..")"
    echo "$FILE" >> "$WORK_DIR/system/system/etc/vpl_apks_count_list.txt"
done <<< "$(find "$WORK_DIR/system/system/preload" -name "*.apk" | sort)"

LOG_STEP_OUT

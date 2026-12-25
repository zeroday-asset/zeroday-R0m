#!/usr/bin/env bash
# Stage microG as ordinary system apps on a freshly assembled c2s tree.
set -eo pipefail
[[ "$TARGET_CODENAME" == c2s && -d "${WORK_DIR:?}/system/system/app" ]]
source "$SRC_DIR/scripts/utils/common_utils.sh"
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT

fetch_verified() {
    curl --retry 3 --proto '=https' -fsSL "$1" -o "$stage/$2"
    echo "$3  $stage/$2" | sha256sum -c -
}
base=https://github.com/microg/GmsCore/releases/download/v0.3.19.252432
fetch_verified "$base/com.google.android.gms-252432038.apk" MicroG.apk \
    9538d04e2a9dec0d4bc6bf1fdc6f10fa1d538633b5c2bef828f4225ab3fe2390
fetch_verified "$base/com.android.vending-85222538.apk" Companion.apk \
    8d4cd000ea32321e6a26f5aa81781d38f9a245420a46061122564b7d284fc82e
# Use only the proxy payload. Do not execute module scripts or grant Play privileges.
fetch_verified https://github.com/nift4/microg_installer_revived/releases/download/v4.2.0-0/microG_Installer_Revived.zip installer.zip \
    115b5621f57d6b3cc1e4b41565e0d8be82efd5cb9a9b6f4f222ede27e1340d12
unzip -p "$stage/installer.zip" system/priv-app/GsfProxy/GsfProxy.apk > "$stage/GsfProxy.apk"

package_id() {
    local id
    id=$(aapt dump permissions "$1" | awk '$1 == "package:" {print $2}')
    [[ "$id" =~ ^[a-zA-Z0-9_.]+$ ]] || { echo "Cannot identify $1" >&2; return 1; }
    echo "$id"
}
declare -A packages=([MicroG]=com.google.android.gms [Companion]=com.android.vending [GsfProxy]=com.google.android.gsf)
for name in "${!packages[@]}"; do
    [[ "$(package_id "$stage/$name.apk")" == "${packages[$name]}" ]]
done

# Inspect manifest IDs, including renamed packages. Retain Samsung setup, WebView,
# DocumentsUI, networking, eSIM and other platform components.
declare -A remove=() seen=()
for partition in system product system_ext vendor odm; do
    root="$WORK_DIR/$partition"
    [[ -d "$root" ]] || continue
    find "$root" -type f -name '*.apk' -print0 > "$stage/list"
    while IFS= read -r -d '' apk; do
        rel="${apk#"$root"/}"
        case "/$rel" in
            */app/*|*/priv-app/*|*/preload/*) ;;
            *) continue ;;
        esac
        id=$(package_id "$apk")
        case "$id" in
            com.google.android.gms|com.android.vending|com.google.android.gsf|com.google.android.gsf.login|\
            com.google.android.setupwizard|com.google.android.partnersetup|com.google.android.onetimeinitializer|\
            com.google.android.backuptransport|com.google.android.syncadapters.contacts|com.google.android.syncadapters.calendar|\
            com.google.android.googlequicksearchbox|com.google.android.youtube|com.google.android.apps.youtube.music|\
            com.google.android.gm|com.google.android.apps.maps|com.google.android.apps.photos|com.google.android.apps.docs)
                seen[$id]=1
                dir="${rel%/*}"
                case "${dir##*/}" in app|priv-app|preload) dir="$rel" ;; esac
                if [[ -d "$root/$dir" ]]; then
                    for sibling in "$root/$dir"/*.apk; do
                        [[ "$(package_id "$sibling")" == "$id" ]] ||
                            { echo "Shared application directory $dir" >&2; exit 1; }
                    done
                fi
                remove["$partition/$dir"]=1 ;;
        esac
    done < "$stage/list"
done
[[ -n "${seen[com.google.android.gms]}" && -n "${seen[com.android.vending]}" ]] ||
    { echo "Unexpected c2s Google package layout" >&2; exit 1; }
for path in "${!remove[@]}"; do
    DELETE_FROM_WORK_DIR "${path%%/*}" "${path#*/}"
done
for name in "${!packages[@]}"; do
    dest="$WORK_DIR/system/system/app/$name"
    install -Dm644 "$stage/$name.apk" "$dest/$name.apk"
    if [[ "$name" == MicroG ]]; then
        mkdir -p "$dest/lib/arm64"
        unzip -jq "$stage/$name.apk" 'lib/arm64-v8a/*.so' -d "$dest/lib/arm64"
    fi
    while IFS= read -r -d '' item; do
        mode=644
        if [[ -d "$item" ]]; then mode=755; fi
        SET_METADATA system "${item#"$WORK_DIR/system/"}" 0 0 "$mode" u:object_r:system_file:s0
    done < <(find "$dest" -print0)
done

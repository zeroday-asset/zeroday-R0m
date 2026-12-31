#!/usr/bin/env bash
# Stage the upstream-signed standalone Titanium browser. Never touch WebView.
set -euo pipefail
[[ "${TARGET_CODENAME:?}" == c2s && -d "${WORK_DIR:?}/system/system/app" ]]
source "$SRC_DIR/scripts/utils/common_utils.sh"
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
version=159.0.8154.112
asset="$version-1797593673-arm64-v8a.apk"
url="https://github.com/jqssun/android-titanium-browser/releases/download/v$version/$asset"
digest=aeb5a4f3a9bca065c8361025d50a431add161dba0884ddd4178a17e062213587
certificate=095540494d53f48ca051bc86c392c46edb29725da5592bd8af3c3d027b3166bb
apk="$stage/$asset"
if [[ -n "${C2S_LOCAL_CACHE_DIR:-}" ]]; then
    install -m644 "$C2S_LOCAL_CACHE_DIR/apps/$asset" "$apk"
else
    curl --proto '=https' --proto-redir '=https' --retry 3 --max-time 900 -fsSL "$url" -o "$apk"
fi
echo "$digest  $apk" | sha256sum -c -
apksigner verify --print-certs "$apk" > "$stage/certs"
mapfile -t certs < <(sed -n 's/^Signer #[0-9]* certificate SHA-256 digest: //p' "$stage/certs")
[[ "${#certs[@]}" == 1 && "${certs[0]}" == "$certificate" ]]
aapt dump badging "$apk" > "$stage/badging"
grep -q "^package: name='io.github.jqssun.helium'" "$stage/badging"
grep -q "versionName='$version'" "$stage/badging"
grep -Eq "^native-code: 'arm64-v8a'[[:space:]]*$" "$stage/badging"
# This APK's manifest has extractNativeLibs=false, and the native libraries
# are stored uncompressed. Preserve the signed APK exactly, without copying
# its ~251 MB of libs a second time.
aapt dump xmltree "$apk" AndroidManifest.xml > "$stage/manifest"
grep -Eq 'android:extractNativeLibs.*0x0([[:space:]]|$)' "$stage/manifest"
python3 - "$apk" <<'PY'
import sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as z:
    libs = [x for x in z.infolist() if x.filename.startswith('lib/')]
    assert libs and all(x.filename.startswith('lib/arm64-v8a/') and x.compress_type == zipfile.ZIP_STORED for x in libs)
    assert any(x.filename == 'lib/arm64-v8a/libchrome.so' for x in libs)
PY
dest="$WORK_DIR/system/system/app/TitaniumBrowser"
[[ ! -e "$dest" ]]
install -Dm644 "$apk" "$dest/TitaniumBrowser.apk"
SET_METADATA system "${dest#"$WORK_DIR/system/"}" 0 0 755 u:object_r:system_file:s0
SET_METADATA system "${dest#"$WORK_DIR/system/"}/TitaniumBrowser.apk" 0 0 644 u:object_r:system_file:s0
echo "Preinstalled Titanium $version, retaining original signature and System WebView"

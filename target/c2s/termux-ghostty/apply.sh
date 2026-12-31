#!/usr/bin/env bash
# Preinstall upstream-signed Termux Ghostty for the personal c2s prerelease.
set -euo pipefail
[[ "${TARGET_CODENAME:?}" == c2s && -d "${WORK_DIR:?}/system/system/app" ]]
source "$SRC_DIR/scripts/utils/common_utils.sh"
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT

version=4.13.1
asset="termux_${version}_arm64-v8a.apk"
url="https://github.com/mrndstvndv/termux-ghostty/releases/download/v${version}/$asset"
digest=f83ad2ee06440cdc22b5f287ec10f2e11b0eba2cf3b8e30aa525c724c5a9abdf
certificate=f24803772e2d722d9074c00e445968014325598b4eda03bada0c6bb7889a05fd
apk="$stage/$asset"
if [[ -n "${C2S_LOCAL_CACHE_DIR:-}" ]]; then
    install -m644 "$C2S_LOCAL_CACHE_DIR/apps/$asset" "$apk"
else
    curl --proto '=https' --proto-redir '=https' --retry 3 --max-time 300 -fsSL "$url" -o "$apk"
fi
echo "$digest  $apk" | sha256sum -c -
apksigner verify --print-certs "$apk" > "$stage/certs"
mapfile -t certs < <(sed -n 's/^Signer #[0-9]* certificate SHA-256 digest: //p' "$stage/certs")
[[ "${#certs[@]}" == 1 && "${certs[0]}" == "$certificate" ]]
aapt dump badging "$apk" > "$stage/badging"
grep -q "^package: name='com.termux'" "$stage/badging"
grep -Eq "^native-code: 'arm64-v8a'[[:space:]]*$" "$stage/badging"
grep -q "versionName='$version'" "$stage/badging"

# Do not overwrite existing installations or add privileged permissions.
for partition in system product system_ext vendor odm; do
    [[ -d "$WORK_DIR/$partition" ]] || continue
    if [[ -n "$(find "$WORK_DIR/$partition" -iname '*termux*' -print -quit)" ]]; then
        echo "Existing Termux files detected; refusing to replace them" >&2
        exit 1
    fi
done
dest="$WORK_DIR/system/system/app/TermuxGhostty"
install -Dm644 "$apk" "$dest/TermuxGhostty.apk"
# The official APK uses compressed native libraries. System apps need them in
# the ABI-specific system app lib directory; the APK itself remains untouched.
mkdir -p "$dest/lib/arm64"
python3 - "$apk" "$dest/lib/arm64" <<'PY'
import pathlib, re, sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as z:
    native = [n for n in z.namelist() if n.startswith("lib/")]
    assert native and all(re.fullmatch(r"lib/arm64-v8a/[A-Za-z0-9_.+-]+\.so", n) for n in native)
    assert len(native) == len(set(native))
    assert "lib/arm64-v8a/libtermux-bootstrap.so" in native
    for n in native:
        p = pathlib.Path(sys.argv[2]) / pathlib.Path(n).name
        p.write_bytes(z.read(n))
        p.chmod(0o644)
PY
while IFS= read -r -d '' item; do
    mode=644
    [[ ! -d "$item" ]] || mode=755
    SET_METADATA system "${item#"$WORK_DIR/system/"}" 0 0 "$mode" u:object_r:system_file:s0
done < <(find "$dest" -print0)
echo "Preinstalled Termux Ghostty $version (upstream signature preserved)"

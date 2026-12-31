#!/usr/bin/env bash
# Local-only c2s prerelease orchestration. No automatic ROM build or publish.
set -eo pipefail
here="$(cd -- "$(dirname -- "$0")" && pwd)"
repo="$(cd -- "$here/../../.." && pwd)"
cache="$repo/out/c2s-local-cache"
manifest="$here/inputs.json"

usage() {
    cat <<'EOF'
Usage: bash target/c2s/local-build/run.sh COMMAND
  doctor                    Report host capacity, permissions and missing tools.
  install-deps --confirm-install
                            Install build dependencies and load required modules.
  prepare [KERNEL_ZIP]      Cache pinned inputs, build host tools, extract firmware.
                            Does not compile a ROM. Supply the saved kernel ZIP
                            or authenticate gh to download it.
  build --confirm-build     Build extended/stock personal ROM from prepared inputs.
  package                   Package an already completed build; never compile.
EOF
}

die() { echo "ERROR: $*" >&2; exit 1; }

doctor() {
    local bad=0 available mem_kb fs cmd
    available=$(df -Pk "$repo" | awk 'END {print $4}')
    mem_kb=$(awk '/^MemTotal:/ {print $2}' /proc/meminfo)
    fs=$(findmnt -n -o FSTYPE -T "$repo" 2>/dev/null || echo unknown)
    printf 'Host: %s; %s logical CPUs; %.1f GiB RAM; %.1f GiB free on %s\n' \
        "$(uname -m)" "$(nproc)" "$(awk "BEGIN{print $mem_kb/1048576}")" \
        "$(awk "BEGIN{print $available/1048576}")" "$fs"
    if [[ "$(uname -m)" != x86_64 ]]; then echo "BLOCKER: use native x86_64 Linux"; bad=1; fi
    if (( mem_kb < 7 * 1048576 )); then echo "BLOCKER: at least 8 GB RAM expected"; bad=1; fi
    if [[ "$fs" != ext4 && "$fs" != btrfs && "$fs" != xfs ]]; then
        echo "BLOCKER: Linux filesystem (ext4, Btrfs or XFS) required"; bad=1
    fi
    local needed=100
    if [[ -f "$repo/out/fw/SM-S926B_EUX/.extracted" && -f "$repo/out/fw/SM-N986B_AUT/.extracted" ]]; then
        needed=35
    fi
    if (( available < needed * 1048576 )); then
        echo "BLOCKER: require at least $needed GiB free; recommend 150+ GiB initially."; bad=1
    fi
    if [[ "$(id -u)" == 0 ]]; then
        echo "BLOCKER: run as a normal build user, with sudo for extraction."; bad=1
    elif ! command -v sudo >/dev/null || ! sudo -n true 2>/dev/null; then
        echo "BLOCKER: noninteractive sudo unavailable; on your own host run sudo -v first."; bad=1
    elif ! sudo -n losetup -f >/dev/null 2>&1; then
        echo "BLOCKER: no usable loop device"; bad=1
    fi
    [[ -c /dev/fuse ]] || { echo "BLOCKER: /dev/fuse missing"; bad=1; }
    local missing=()
    for cmd in 7z aapt apksigner bc brotli cargo clang cmake cpio curl ffmpeg \
        flock getfattr git java javac lz4 make perl protoc python3 rsync xxd zip zstd \
        unzip cwebp losetup findmnt; do
        command -v "$cmd" >/dev/null || missing+=("$cmd")
    done
    if (( ${#missing[@]} )); then echo "BLOCKER: missing tools: ${missing[*]}"; bad=1; fi
    if [[ -f "$repo/out/fw/SM-S926B_EUX/.extracted" && -f "$repo/out/fw/SM-N986B_AUT/.extracted" ]]; then
        echo "Existing firmware markers found (versions verified by prepare/build)."
    fi
    return "$bad"
}

install_deps() {
    [[ "$1" == --confirm-install && "$#" == 1 ]] || die "install-deps requires --confirm-install"
    [[ "$(id -u)" != 0 ]] || die "Run as your normal user"
    # Ubuntu 24.04 recommended; Debian 13 also has these package families.
    . /etc/os-release
    [[ "$ID" == ubuntu || "$ID" == debian ]] || die "Native Ubuntu/Debian host required"
    sudo apt-get update
    sudo apt-get install -y --no-install-recommends \
        aapt apksigner attr bc bison brotli build-essential cargo ccache clang cmake \
        cpio curl ffmpeg flex fuse3 gcc-aarch64-linux-gnu g++-aarch64-linux-gnu \
        git jq kmod libbrotli-dev libbz2-dev libelf-dev libfuse3-dev libgtest-dev \
        liblz4-dev libncurses-dev libpcre2-dev libprotobuf-dev libssl-dev \
        libunwind-dev libzstd-dev lld lz4 openjdk-17-jdk-headless p7zip-full \
        protobuf-compiler python3 python-is-python3 rsync rustc unzip \
        util-linux webp wget xxd zip zstd ca-certificates gh
    # A native host/VM must expose loop and FUSE; do not broaden privileges.
    for module in loop fuse erofs f2fs; do
        sudo modprobe "$module" || echo "Check whether $module is built into this kernel"
    done
    echo "Dependencies installed. If Cargo is too old for samloader-rs, install a current official Rust toolchain."
    echo "Run doctor before prepare. No ROM build was started."
}

configure() {
    cd "$repo"
    [[ "$(git rev-parse HEAD:target/c2s/root)" == "$(jq -r .kernel.root_tree "$manifest")" ]] ||
        die "Kernel source changed; refusing to pair with cached kernel"
    export SRC_DIR="$repo"
    export C2S_KERNEL_PROFILE=extended C2S_KSU_DRIVER=bundled C2S_SERVICES=stock
    export C2S_LOCAL_CACHE_DIR="$cache" C2S_ROOT_KERNEL_DIR="$cache/kernel"
    export C2S_COMPANIONS_DIR="$cache/companions"
    export C2S_PERSONAL_DEBLOAT=1 C2S_TITANIUM=1 C2S_TERMUX_GHOSTTY=1 C2S_SOUND_LIBRARY=1
    unset GITHUB_ACTIONS
    export JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64
    [[ -x "$JAVA_HOME/bin/javac" ]] || die "Install JDK 17"
    export PATH="$JAVA_HOME/bin:$PATH"
    mkdir -p "$cache" "$repo/out"
    exec 9>"$cache/.lock"
    flock -n 9 || die "Another Artisan local job is running"
    source ./buildenv.sh c2s || die "Cannot initialize c2s build environment"
}

firmware_one() {
    local kind="$1" mode="$2" model csc version flag entry fw odin
    model=$(jq -r ".firmware.$kind.model" "$manifest")
    csc=$(jq -r ".firmware.$kind.csc" "$manifest")
    version=$(jq -r ".firmware.$kind.version" "$manifest")
    if [[ "$kind" == source ]]; then entry="$SOURCE_FIRMWARE"; else entry="$TARGET_FIRMWARE"; fi
    [[ "$entry" == "$model/$csc/"* ]] || die "Unexpected $kind firmware configuration"
    fw="$FW_DIR/${model}_${csc}"; odin="$ODIN_DIR/${model}_${csc}"
    if [[ -f "$fw/.extracted" ]]; then
        [[ "$(cat "$fw/.extracted")" == "$version" ]] || die "Existing $kind extraction is a different version; move it aside manually."
        [[ -d "$fw/system" && -s "$fw/fs_config-system" && -s "$fw/file_context-system" ]] ||
            die "Incomplete $kind extraction despite completion marker"
        echo "Reusing extracted $model $version"
        return
    fi
    [[ "$mode" == prepare ]] || die "$kind firmware is not prepared"
    if [[ -f "$odin/.downloaded" ]]; then
        [[ "$(cat "$odin/.downloaded")" == "$version" ]] || die "Cached Odin firmware differs; move it aside manually."
    else
        ./scripts/download_fw.sh --ignore-source --ignore-target --version "$version" "$entry"
        [[ "$(cat "$odin/.downloaded")" == "$version" ]] || die "Firmware download marker mismatch"
    fi
    ./scripts/extract_fw.sh --ignore-source --ignore-target "$entry"
    [[ "$(cat "$fw/.extracted")" == "$version" ]] || die "Firmware extraction marker mismatch"
}

prepare() {
    doctor || die "Host preflight failed"
    configure
    local args=()
    if [[ -n "$1" ]]; then args+=(--kernel-archive "$1"); fi
    # Prevent a changing release API from blocking a prepared environment.
    python3 "$here/prepare-inputs.py" --cache "$cache" "${args[@]}"
    git submodule update --init --recursive
    if ./scripts/build_dependencies.sh --check-tools; then
        echo "Reusing existing compiled Artisan tools"
    else
        ./scripts/build_dependencies.sh
    fi
    # Keep the user's existing sudo authorization alive only during extraction.
    local parent=$BASHPID keeper
    (while kill -0 "$parent" 2>/dev/null; do sudo -n -v || exit; sleep 45; done) &
    keeper=$!
    trap 'kill "$keeper" 2>/dev/null || true' EXIT
    firmware_one source prepare
    firmware_one target prepare
    kill "$keeper" 2>/dev/null || true
    trap - EXIT
    echo "Environment prepared; ROM compilation has NOT been started."
}

compile() {
    [[ "$#" == 1 && "$1" == --confirm-build ]] || die "Explicit --confirm-build required; no compilation started"
    doctor || die "Host preflight failed"
    configure
    python3 "$here/prepare-inputs.py" --cache "$cache" --check-only
    ./scripts/build_dependencies.sh --check-tools || die "Run prepare first"
    firmware_one source check
    firmware_one target check
    local stamp log
    stamp=$(mktemp "$cache/build-start.XXXXXX")
    log="$cache/build-$(date -u +%Y%m%dT%H%M%SZ).log"
    # Only cached APK/JAR trees with matching hashes are reused by make_rom.
    # The working image tree and signed flashable ZIP are regenerated.
    ./scripts/make_rom.sh --use-apk-cache 2>&1 | tee "$log"
    local roms=()
    mapfile -d '' -t roms < <(find "$OUT_DIR" -maxdepth 1 -type f -name '*_c2s-sign.zip' -newer "$stamp" -print0)
    rm -f "$stamp"
    [[ "${#roms[@]}" == 1 ]] || die "Expected one new recovery-flashable ZIP"
    printf '%s\n%s\n' "$(git rev-parse HEAD)" "${roms[0]}" > "$cache/last-rom"
    package
}

package() {
    [[ -f "$cache/last-rom" ]] || die "No successfully completed local build recorded"
    local record commit rom tmp destination name pack
    mapfile -t record < "$cache/last-rom"
    [[ "${#record[@]}" == 2 ]] || die "Invalid build record"
    commit="${record[0]}"; rom="${record[1]}"
    [[ "$commit" == "$(git rev-parse HEAD)" && "$rom" == "$OUT_DIR/"* && -f "$rom" ]] ||
        die "Recorded ROM is missing or was built from another commit"
    name="$(basename "$rom")"
    destination="$repo/dist/local-$commit-${name%.zip}"
    [[ ! -e "$destination" ]] || die "Package already exists: $destination"
    mkdir -p "$repo/dist"
    tmp=$(mktemp -d "$repo/dist/.packaging.XXXXXX")
    mkdir -p "$tmp/01-ROM" "$tmp/04-Restore-Boot" "$tmp/05-Audio" "$tmp/06-Personal-Apps"
    echo "Checking flashable ZIP and boot image"
    unzip -tq "$rom"
    unzip -p "$rom" boot.img > "$tmp/04-Restore-Boot/boot-before-KPM.img"
    test "$(stat -c %s "$tmp/04-Restore-Boot/boot-before-KPM.img")" -eq 61865984
    avbtool verify_image --image "$tmp/04-Restore-Boot/boot-before-KPM.img"
    unzip -p "$rom" dtbo.img > "$tmp/04-Restore-Boot/dtbo.img"
    test -s "$tmp/04-Restore-Boot/dtbo.img"
    cp -a "$C2S_COMPANIONS_DIR/." "$tmp/"
    pack=ViPER4Android-Presets-v4.0.0-Recommended.zip
    cp "$cache/audio/$pack" "$tmp/05-Audio/"
    cp "$here/../baseline/VIPER.txt" "$tmp/05-Audio/"
    cp "$here/../baseline/START-HERE.txt" "$tmp/00-START-HERE.txt"
    cp "$here/../titanium/README.md" "$tmp/06-Personal-Apps/Titanium.md"
    cp "$here/../termux-ghostty/README.md" "$tmp/06-Personal-Apps/Termux-Ghostty.md"
    cp "$here/../personal-debloat/README.md" "$tmp/06-Personal-Apps/Personal-debloat.md"
    cp "$C2S_ROOT_KERNEL_DIR"/{kernel.config,kernel-sources.txt} "$tmp/"
    printf 'ROM source %s\nReused kernel run 51939214505; artifact 17909323520\n' "$commit" >> "$tmp/kernel-sources.txt"
    cp "$manifest" "$tmp/local-inputs.json"
    # Keep the completed ROM until packaging succeeds. Hardlink on this same
    # disk so we don't duplicate several gigabytes; fall back to a reflink/copy.
    ln "$rom" "$tmp/01-ROM/$name" || cp --reflink=auto "$rom" "$tmp/01-ROM/$name"
    (cd "$tmp"; find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)
    mv "$tmp" "$destination"
    echo "Packaged locally: $destination"
    echo "Flashable: $destination/01-ROM/$name"
    echo "No GitHub upload or Actions run started."
}

command=${1:-doctor}
if (( $# )); then shift; fi
case "$command" in
    doctor) [[ "$#" == 0 ]] || die "doctor takes no arguments"; doctor ;;
    install-deps) install_deps "$@" ;;
    prepare) [[ "$#" -le 1 ]] || die "prepare accepts one optional kernel archive"; prepare "${1:-}" ;;
    build) compile "$@" ;;
    package) [[ "$#" == 0 ]] || die "package takes no arguments"; configure; python3 "$here/prepare-inputs.py" --cache "$cache" --check-only; package ;;
    -h|--help|help) usage ;;
    *) usage; exit 2 ;;
esac

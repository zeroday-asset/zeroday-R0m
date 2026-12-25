#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later

set -euo pipefail

source_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
output_dir="$(realpath -m "${1:?Specify an output directory}")"
kernel_rev=0fc53c9a554ec990732c0cdf9cc9e434a15139dd
driver="${C2S_KSU_DRIVER:-bundled}"
driver_uapi=5
# KernelSU Next legacy version = 30000 + revision count + 289.
case "$driver" in
    bundled)
        ksu_rev=c81cdf51c3bb606836c6fc9a7cc858053eb0bc62
        export KSU_VERSION_OVERRIDE=33313
        export KSU_VERSION_TAG_OVERRIDE=c81cdf51-c2s-susfs
        ;;
    updated)
        # Last legacy UAPI 5 base, plus compatible fixes from December.
        ksu_rev=465490a26667ba4cf00b3be975a7e28e53978829
        export KSU_VERSION_OVERRIDE=33314
        export KSU_VERSION_TAG_OVERRIDE=465490a2-c2s-fixes
        ;;
    upstream)
        driver_uapi=7
        ksu_rev=aff55cb161b41be6668079b32db9b8609c7640fa
        export KSU_VERSION_OVERRIDE=33337
        export KSU_VERSION_TAG_OVERRIDE=aff55cb1-c2s
        ;;
    *) echo "Unknown C2S_KSU_DRIVER: $driver" >&2; exit 2 ;;
esac
mode=${2:-}
if (( $# > 2 )) || [[ -n "$mode" && ( "$mode" != --check-driver || "$driver" == bundled ) ]]; then
    echo "Expected --check-driver with the updated or upstream driver" >&2
    exit 2
fi

profile="${C2S_KERNEL_PROFILE:-baseline}"
case "$profile" in
    baseline|extended) ;;
    *) echo "Unknown C2S_KERNEL_PROFILE: $profile" >&2; exit 2 ;;
esac

work_dir="$(mktemp -d)"
# Snapshots must not inherit a surrounding Git worktree if TMPDIR is in the ROM.
export GIT_CEILING_DIRECTORIES="$work_dir"
trap 'rm -rf -- "$work_dir"' EXIT
mkdir -p "$work_dir/kernel" "$output_dir"

# CI refreshes companions separately before restoring any kernel cache.
if [[ "$mode" == --check-driver && "$driver" == upstream ]]; then
    echo "Compile-only test of upstream UAPI 7. No manager or images will be packaged."
elif [[ "$driver" != bundled || -z "${C2S_COMPANIONS_DIR:-}" ]]; then
    python3 "$source_dir/../baseline/ksu_manager.py" "$output_dir" "$driver_uapi"
fi

download_tree() {
    local repository="$1" revision="$2" directory="$3"
    curl --fail --silent --show-error --location --retry 3 \
        "https://codeload.github.com/$repository/tar.gz/$revision" -o "$work_dir/source.tar.gz"
    tar -xzf "$work_dir/source.tar.gz" -C "$directory" --strip-components=1
    rm "$work_dir/source.tar.gz"
}

download_tree Android-Artisan/android_kernel_samsung_exynos990 "$kernel_rev" "$work_dir/kernel"
cd "$work_dir/kernel"
git apply --whitespace=error-all "$source_dir/cirrus-cal-retry.patch"
python3 "$source_dir/test-cirrus-cal.py" "$PWD"
mkdir -p KernelSU-Next toolchain/clang_14
download_tree KernelSU-Next/KernelSU-Next "$ksu_rev" KernelSU-Next
if [[ "$driver" != bundled ]]; then
    if [[ "$driver" == updated ]]; then
        git -C KernelSU-Next apply --whitespace=error-all "$source_dir/next-stable.patch"
    fi
    # The newer driver already contains the SELinux locking changes.
    git apply --whitespace=error-all "$source_dir/next-manual-api.patch"
else
    git -C KernelSU-Next apply "$source_dir/kernelsu-susfs.patch"
fi
grep -Fx "#define KERNEL_SU_UAPI_VERSION $driver_uapi" KernelSU-Next/uapi/supercall.h
git -C KernelSU-Next apply "$source_dir/sulog-user-argv.patch"
python3 "$source_dir/test-sulog.py" KernelSU-Next
if [[ "$profile" == extended ]]; then
    bash "$source_dir/extended.sh" prepare "$PWD"
fi
required=(MODEL_C2S MFD_CS35L41 SND_SOC_CS35L41 COMPAT SECURITY_SELINUX KSU_MANUAL_HOOK KSU KALLSYMS KALLSYMS_ALL EROFS_FS)
if [[ "$driver" == bundled ]]; then
    printf '\nCONFIG_KSU_SUSFS=y\n# CONFIG_KSU_SUSFS_TRY_UMOUNT is not set\n' >> arch/arm64/configs/ksu.config
    required+=(KSU_SUSFS KSU_SUSFS_SUS_MOUNT)
fi

if [[ "$mode" == --check-driver ]]; then
    bash "$source_dir/check-next-driver.sh" "$profile" "$driver_uapi"
else
    curl --fail --silent --show-error --location --retry 3 \
        'https://android.googlesource.com/platform/prebuilts/clang/host/linux-x86/+archive/refs/tags/android-13.0.0_r13/clang-r450784d.tar.gz' \
        -o "$work_dir/clang.tar.gz"
    tar -xzf "$work_dir/clang.tar.gz" -C toolchain/clang_14
    rm "$work_dir/clang.tar.gz"
    bash build.sh -m c2s -k y -r n
fi
if [[ "$profile" == extended ]]; then
    bash "$source_dir/extended.sh" verify "$PWD"
fi
for config in "${required[@]}"; do
    grep -Fx "CONFIG_${config}=y" out/.config
done
if [[ "$driver" != bundled ]]; then
    grep -Fx '# CONFIG_KSU_DISABLE_MANAGER is not set' out/.config
    grep -Fx '# CONFIG_KSU_DISABLE_POLICY is not set' out/.config
    if grep -q '^CONFIG_KSU_SUSFS=y' out/.config; then
        echo "Unexpected third-party configuration in upstream driver" >&2
        exit 1
    fi
fi
if [[ "$mode" == --check-driver ]]; then
    install -m 0644 out/.config "$output_dir/driver-check.config"
    echo "Verified $ksu_rev ($KSU_VERSION_OVERRIDE), $profile, ARM64 partial link only"
    exit 0
fi
toolchain/clang_14/bin/llvm-nm out/vmlinux > "$work_dir/kernel-symbols"
if [[ "$driver" == bundled ]]; then
    grep -E '[[:space:]]susfs_init$' "$work_dir/kernel-symbols"
fi
grep -E '[[:space:]]ksu_handle_sys_reboot$' "$work_dir/kernel-symbols"
if grep -q 'susfs_is_current_in_container' "$work_dir/kernel-symbols"; then
    echo 'Unexpected experimental container hook in baseline kernel' >&2
    exit 1
fi
# March's GoRhanHee workaround exposed a stock config instead of the real one.
# Keep runtime capability reports truthful and archive the same config we built.
gzip -cd out/kernel/config_data.gz > "$work_dir/embedded.config"
cmp out/.config "$work_dir/embedded.config"
install -m 0644 build/out/c2s/{boot,dtbo}.img "$output_dir/"
install -m 0644 out/.config "$output_dir/kernel.config"
{
    printf 'Artisan kernel %s\nKernelSU Next %s\nProfile %s\n' "$kernel_rev" "$ksu_rev" "$profile"
    printf 'Driver %s (%s) UAPI %s\n' "$driver" "$KSU_VERSION_OVERRIDE" "$driver_uapi"
    printf 'Cirrus calibration patch SHA256 %s\n' "$(sha256sum "$source_dir/cirrus-cal-retry.patch" | cut -d' ' -f1)"
    printf 'SU Log patch SHA256 %s\n' "$(sha256sum "$source_dir/sulog-user-argv.patch" | cut -d' ' -f1)"
    if [[ "$profile" == extended ]]; then
        printf 'Baseband Guard %s\n' "$(git -C security/baseband-guard rev-parse HEAD)"
    fi
} > "$output_dir/kernel-sources.txt"

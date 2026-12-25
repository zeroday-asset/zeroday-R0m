#!/usr/bin/env bash
# Prepare or check the opt-in profile in the ROM's disposable kernel checkout.
set -euo pipefail

module=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
cd "${2:?Expected kernel checkout path}"
configs=arch/arm64/configs
fragment=$configs/artisan.config
bbg=security/baseband-guard
revision=48d9fdea643bcb41d204541400e9d8656b97a54f

case "${1:-}" in
    prepare)
        # This 4.19 tree backports DEFINE_LSM. Use its existing order, including
        # SELinux, instead of applying the legacy BBG SELinux credential edits.
        grep -q '^#define DEFINE_LSM(lsm)' include/linux/lsm_hooks.h || {
            echo "Baseband Guard requires the bpf111 LSM backport" >&2
            exit 1
        }
        lsm=$(sed -n 's/^CONFIG_LSM="\(.*\)"$/\1/p' "$configs/exynos9830_defconfig")
        [[ ",$lsm," == *,selinux,* && ",$lsm," != *,baseband_guard,* ]] || {
            echo "Unexpected Exynos LSM list: $lsm" >&2
            exit 1
        }
        if [[ ! -d "$bbg/.git" ]]; then
            git clone --no-checkout https://github.com/vc-teahouse/Baseband-guard.git "$bbg"
            git -C "$bbg" checkout --detach "$revision"
        fi
        head=$(git -C "$bbg" rev-parse HEAD)
        changes=$(git -C "$bbg" status --porcelain)
        if [[ "$head" != "$revision" || -n "$changes" ]]; then
            echo "Expected a clean Baseband Guard checkout at $revision in $PWD/$bbg" >&2
            exit 1
        fi
        patches=("$module/extended-kernel.patch" "$module/droidspaces-cgroup.patch")
        if ! git apply --reverse --check "${patches[@]}" 2>/dev/null; then
            git apply --whitespace=error-all "${patches[@]}"
        fi
        cat "$module/droidspaces.config" "$module/extended.config" > "$fragment"
        printf 'CONFIG_LSM="%s,baseband_guard"\n' "$lsm" >> "$fragment"
        ;;
    verify)
        # Kconfig can silently discard settings when dependencies change.
        [[ -s "$fragment" && -s out/.config ]] || {
            echo "Missing $fragment or out/.config in $PWD" >&2
            exit 1
        }
        grep -Fxq 'CONFIG_KSU=y' out/.config || {
            echo "Expected KernelSU in the boot kernel" >&2
            exit 1
        }
        while IFS= read -r setting; do
            [[ "$setting" == CONFIG_* ]] || continue
            grep -Fxq "$setting" out/.config || {
                echo "Kernel configuration missing $setting" >&2
                exit 1
            }
        done < "$fragment"
        ;;
    *)
        echo "Usage: $0 prepare|verify KERNEL_DIR" >&2
        exit 2
        ;;
esac

#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Run inside the prepared, pinned Artisan source tree. No device images are made.
set -euo pipefail
profile=${1:?Specify baseline or extended}
uapi=${2:?Specify the driver interface version}
make_args=(-j"${JOBS:-4}" LLVM=1 LLVM_IAS=1 ARCH=arm64 O=out)
fragments=(exynos9830_defconfig c2s.config ksu.config)
objects=(fs/exec.o fs/open.o fs/read_write.o fs/stat.o fs/devpts/inode.o
         drivers/input/input.o kernel/reboot.o security/security.o
         drivers/mfd/cirrus-cal.o sound/soc/codecs/cs35l41.o)
archives=(drivers/kernelsu/built-in.a security/selinux/built-in.a)
targets=(drivers/kernelsu/)
if [[ "$profile" == extended ]]; then
    fragments+=(artisan.config)
    objects+=(kernel/cgroup/cgroup.o net/core/netprio_cgroup.o)
    archives+=(security/baseband-guard/built-in.a)
    targets+=(security/baseband-guard/)
fi
make "${make_args[@]}" "${fragments[@]}"
# Generate the policy headers before building users of flask.h.
make "${make_args[@]}" security/selinux/
make "${make_args[@]}" "${targets[@]}" "${objects[@]}"

# A .a alone can contain references to missing hooks. Join the caller objects
# with the entire driver, then check the resulting ARM64 relocatable object.
(
    cd out
    ld.lld -r -o next-check.o --whole-archive "${archives[@]}" --no-whole-archive "${objects[@]}"
    llvm-readelf -h next-check.o > next-check.header
    grep -Eq 'Machine:[[:space:]]+AArch64' next-check.header
    llvm-nm --undefined-only next-check.o > next-check.undefined
    if grep -E '[[:space:]](ksu_|kernelsu_|selinux_|avc_)' next-check.undefined; then
        echo "Unresolved KernelSU or SELinux references" >&2
        exit 1
    fi
    llvm-nm --defined-only next-check.o > next-check.symbols
    symbols=(cirrus_cal_apply kernelsu_init ksu_handle_execveat ksu_handle_sys_read ksu_handle_sys_reboot
             ksu_sulog_capture_manual_execve ksu_throne_tracker_init)
    if [[ "$uapi" == 7 ]]; then
        symbols+=(ksu_module_blacklist_init ksu_get_uid_policy_snapshot)
    else
        symbols+=(require_load_policy_perm)
    fi
    for symbol in "${symbols[@]}"; do
        grep -E "[[:space:]]T ${symbol}$" next-check.symbols
    done
)

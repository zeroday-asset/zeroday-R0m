# N986B root crash audit, 2026-11-27

Audited shipped baseline ROM commit e042501e17a5ead58483efab6fc9e88385c3861b,
Artisan kernel e09780863f024ad1d0953ac096facacd620c0111 and KernelSU Next
c81cdf51c3bb606836c6fc9a7cc858053eb0bc62, with the shipped kernelsu-susfs.patch.
Original successful ROM run: https://github.com/zeroday-asset/zeroday-R0m/actions/runs/43019677727

## Confirmed source defect; device cause remains unconfirmed

kernel/feature/selinux_hide.c installs fops hooks from its initialization
kthread, second-stage init callback, and post-fs-data callback. The installers
check a saved original pointer and subsequently save/replace the fops slot,
without a shared lock. Two callers can both pass the check; the second can
save the first caller's replacement as the original. Calling the replacement's
passthrough path then recurses. ksu_status_open uses passthrough for UID <10000,
including root. This is a credible mechanism for root-associated kernel crashes,
but no panic trace from this phone establishes that this occurred here.
The older related upstream report is https://github.com/KernelSU-Next/KernelSU-Next/issues/1478.
This pin has one core initialization owner; the remaining concurrent boot
callback installers, rather than a duplicated core init call, are the defect
addressed here.

The installers also retain their original pointer after a failed patch,
preventing later boot-stage retries. The candidate serializes all three
installers, refuses to save its own replacement as an original, publishes
originals before patching, and resets unpublished state when patching fails.
It keeps SELinux enforcement and the existing SUSFS feature configuration.

## Checks and limits

The host test compiles the actual three installer function bodies with mocks.
The unpatched control fails the concurrent-install check. The corrected source
passes 100 rounds of 16 concurrent callers, plus individual patch-failure retry,
missing-path retry and preexisting-self-hook rejection tests, with address and
undefined-behavior sanitizers. Leak checking is disabled because the local
execution environment runs under ptrace. This checks installer behavior, not
Android runtime behavior, real kernel memory patching, or the complete KSU code.
The GitHub workflow separately compiles the actual c2s kernel with the candidate.

The prior SELinux policy-lock/GFP_ATOMIC fix is already in the shipped
integration. It was not omitted by the custom kernel build path. The default
root profile inherits its mount namespace; the explored setns/commit_creds
hypothesis is not established for this kernel. No concrete seccomp or credential
fault was established in the audit. Vector/Meow installation postdates the
reported initial failures and cannot explain their onset.

The two supplied shizuku-live files are identical. They end at 03:31:30.200
before the relevant restart and contain no confirming panic/backtrace for it.
TWRP logs are separate recovery logs. A post-failure Android bugreport and/or
persisted kernel crash log is required to distinguish a framework restart from
a kernel restart and confirm the fault location. A successful compile will not
mean this phone's root crash is fixed.

## Candidate build outputs

The workflow builds only the kernel, not a replacement full ROM. Its boot.img
is a raw compiler/build-script output, not the finalized ROM partition image;
do not treat the compile-inputs archive as a ready-to-flash release. vmlinux
and System.map are retained for resolving an actual kernel crash trace.
The original baseline branch/release is unchanged.

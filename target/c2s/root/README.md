# Note20 Ultra kernel builds

The Exynos SM-N986B/DS target is `c2s`. The ROM incorporates ArtisanROM Aether
4.0.2 through `b576e112`. Both profiles use ArtisanKRNL 5.0.0 (`0fc53c9a`)
and the KernelSU Next manual hook. The bundle uses `c81cdf51` by default.
Image builds record source revisions, the driver version and the SU Log
patch checksum in `kernel-sources.txt`.

## Updated driver compatibility check

The driver is selected separately from the baseline or extended kernel
configuration. The official Manager 3.4.2 requires an exact interface
match for full functionality. It uses UAPI 5 and lists 33188 as its minimum
driver version. The APK build number is independent of the driver number.

| `C2S_KSU_DRIVER` | Source | Manager interface | Use |
| --- | --- | --- | --- |
| `bundled` | `c81cdf51` (33313) | 5 | Unchanged default for existing bundle workflows |
| `updated` | `465490a2` (33314) with selected December fixes | 5 | Standalone candidate for Manager 3.4.2 |
| `upstream` | `aff55cb1` (33337) | 7 | Compile check only until a matching stable manager is available |

The updated driver uses the last UAPI 5 revision on the upstream legacy
branch. `next-stable.patch` backports manager rescanning, file notification
lifetime fixes, file reference handling, safer SELinux allocation, policy
permission checks and rate limiting for rejected requests. It retains the
version 5 interface without changing the advertised version. The newer
preinit and UID snapshot interfaces are excluded.

Both new paths use upstream's SELinux locking fix, align the Artisan read
and exec calls with the driver signatures and retain the SU Log repair.
Neither includes the third-party SUSFS integration.

For a source and link check, run from the ROM root with Clang, LLD, LLVM
tools, make, a host C compiler, bc, bison, flex, libelf and OpenSSL development
headers available, along with the manager verification tools below.

```bash
C2S_KSU_DRIVER=updated C2S_KERNEL_PROFILE=extended \
  bash target/c2s/root/build-kernel.sh out/c2s-driver-check --check-driver
```

This mode uses LLVM on PATH. It builds the driver, SELinux and the kernel
callers, partially links the ARM64 objects and checks the resolved configuration.
The extended check also links Baseband Guard and the affected cgroup code.
A successful check leaves `driver-check.config` in the output directory.
The updated check also verifies the manager. The upstream compile check
skips manager packaging. Neither produces a boot image or establishes that
a device boots or recognizes the manager.

Without `--check-driver`, the standalone builder uses Artisan's Android Clang
toolchain for an image build. Keep a separate output directory per driver and
profile. The raw boot and DTBO images are build inputs for ROM packaging.

## SU Log repair

Samsung's reset record showed a kernel panic in `__pi_strnlen` called by
`ksu_sulog_capture`. The manual hook in `fs/exec.c` passes a kernel filename
and the address of a `struct user_arg_ptr`. Reading that wrapper as an array
of kernel strings could dereference an invalid address. The old code also
measured a local buffer before copying any bytes into it.

The repair uses the existing native and compat userspace readers. An unreadable
argument list leaves the argument text empty. The event still records the
filename. The patch leaves the logging toggle and permission checks unchanged.
The build runs `test-sulog.py` against the patched sources with simulated user
memory before compiling. This does not test a running phone.

## Speaker calibration

The c2s kernel applies `cirrus-cal-retry.patch` to the CS35L41 driver.
On two recorded boots, the audio service received a termination signal
during receiver DSP startup. All four receiver calibration reads failed.
The bottom amplifier subsequently loaded its calibration. The original
driver cached failed reads as complete, which could keep fallback values
in use after the service restarted.

On a read failure the patched driver uses the existing amplifier defaults,
marks missing monitor calibration invalid and retries the full set on the
next DSP power-up. It only caches complete reads. It keeps the original
12-byte file format and adds a separate terminator for parsing. It does
not write to EFS, raise gain or disable speaker protection.

`test-cirrus-cal.py` uses the patched C functions with simulated read errors,
short reads and malformed records. The ARM64 check also compiles the
calibration and codec objects. Neither test measures loudness. During device
validation, keep the phone away from the ear, start at low volume, and compare
ringtone preview with ordinary media. After a service restart check whether
the receiver reports valid monitor calibration on the next power-up.

The previous ROM also reported missing SoundBoosterEQ stages. The shared
Exynos 990 port replaces the source's newer SoundBooster stack with the
target's 1050 stack. The kernel change leaves that separate ROM issue open.

## Build profiles

Choose a profile in the **Build N986B bundle** workflow, or set
`C2S_KERNEL_PROFILE` when running `build-kernel.sh OUTPUT_DIRECTORY`.
Use separate output directories. Standalone builds need Python 3.11+, curl,
aapt and apksigner to fetch the latest stable manager. They put the verified
APK under `03-Root` and record its version in `manager-source.json`. The bundle
workflows fetch it separately so kernel cache hits cannot pin an older APK.
Direct builds through the generic Exynos
ROM workflow also apply the c2s logging fix, but omit the extended profile.

- **baseline** is the default for isolating the logging repair.
- **extended** adds the following features to the same kernel.

| Feature | Kernel changes |
| --- | --- |
| Droidspaces | Namespaces, cgroup limits and legacy cpuset aliases, overlayfs, FUSE, veth, bridge, IPv4 and IPv6 NAT, macvlan and container firewall options |
| NET | BBR, FQ, IPv4 TTL, IPv6 hop limit, IP sets and additional congestion control options from the hworr configuration |
| Baseband Guard | Pinned security module at `48d9fdea`, appended to the existing LSM order with SELinux retained |

The extended build checks each requested setting against the resolved config.
Both builds compare the embedded configuration with the build output. Neither
enables the historical experimental container exception. Existing mount
filtering may still interfere with containers. No Droidspaces userspace or
native ZeroMount driver is added here. Installing a ZeroMount metamodule alone
does not establish native kernel support.

Keep SU Log off on older affected kernels. Validate boot and ordinary use
before checking logging on a patched device with a recovery plan. Use a
harmless command without secrets and check that the phone stays up and that
its log entry appears. Container networking, resource limits and Baseband
Guard startup also need on-device validation. Avoid destructive partition tests.

See the [bundle notes](../baseline/README.md) for the packaging checks.

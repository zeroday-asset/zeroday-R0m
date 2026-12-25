# Note20 Ultra kernel builds

The Exynos SM-N986B/DS target is `c2s`. The ROM incorporates ArtisanROM Aether
4.0.2 through `b576e112`. Both profiles use ArtisanKRNL 5.0.0 (`0fc53c9a`)
and the same KernelSU Next manual hook (`c81cdf51`). The full source revisions
and SU Log patch checksum are recorded in `kernel-sources.txt` in each build.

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

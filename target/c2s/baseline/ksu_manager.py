#!/usr/bin/env python3
"""Resolve the official stable Next manager independently of the legacy driver."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

REPOSITORY = "KernelSU-Next/KernelSU-Next"
RELEASES = f"https://github.com/{REPOSITORY}/releases"
LATEST = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
# The manual-hook driver checks the APK v2 signing certificate in kernel/Kbuild.
SIGNER = "79e590113c4c4c0c222978e413a5faa801666957b1212a328e46c00c69821bf7"
MIN_CODE = 33355
MIN_DIGEST = "774a5511f7034a4930e881114e202319cbdc34c5aaaa5c7c6b6d2902364e4c58"
CURL = ["curl", "--proto", "=https", "--fail", "--location", "--silent",
        "--show-error", "--retry", "3", "--max-time", "300"]


def select_manager(release):
    tag = release["tag_name"]
    if release["draft"] or release["prerelease"] or not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
        raise ValueError("Expected an official stable KernelSU Next release")
    pattern = re.compile(rf"KernelSU_Next_{re.escape(tag)}_([0-9]+)-release\.apk")
    matches = [(asset, int(match[1])) for asset in release["assets"]
               if asset["state"] == "uploaded" and (match := pattern.fullmatch(asset["name"]))]
    if len(matches) != 1:
        raise ValueError(f"{tag}: expected exactly one standard manager APK")
    asset, code = matches[0]
    digest = asset.get("digest") or ""
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", digest):
        raise ValueError(f"{tag}: missing release SHA-256")
    sha256 = digest.removeprefix("sha256:")
    if code < MIN_CODE or (code == MIN_CODE and sha256 != MIN_DIGEST):
        raise ValueError(f"{tag}: older or replaced manager build")
    return {
        "name": "03-Root/KernelSU_Next-release.apk",
        "url": f"{RELEASES}/download/{tag}/{asset['name']}",
        "sha256": sha256,
        "source": f"{RELEASES}/tag/{tag}",
        "version": tag,
        "versionCode": code,
        "signer_sha256": SIGNER,
    }


def verify_manager(apk, item):
    with apk.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != item["sha256"]:
            raise ValueError("Manager APK checksum mismatch")
    report = subprocess.check_output(
        ["apksigner", "verify", "--verbose", "--print-certs", apk], text=True)
    signers = re.findall(r"^Signer #\d+ certificate SHA-256 digest: (\w+)$", report, re.M)
    if signers != [SIGNER] or "Verified using v2 scheme (APK Signature Scheme v2): true" not in report:
        raise ValueError("Manager APK does not match the driver's expected v2 signer")
    info = subprocess.check_output(["aapt", "dump", "badging", apk], text=True)
    expected = (f"package: name='com.rifsxd.ksunext' versionCode='{item['versionCode']}' "
                f"versionName='{item['version']}'")
    if not info.startswith(expected):
        raise ValueError("Unexpected manager package or version")
    sdk = re.search(r"^sdkVersion:'([0-9]+)'", info, re.M)
    if not sdk or int(sdk[1]) > 36:
        raise ValueError("Manager must support Android 16 (API 36)")


def release_interface(header):
    # The release JNI and the driver both use uapi/supercall.h. The Kotlin
    # manager requires equality even if the driver exceeds its minimum build.
    matches = re.findall(
        r"^(?:#define\s+KERNEL_SU_UAPI_VERSION\s+|"
        r"static const __u32 KERNEL_SU_UAPI_VERSION\s*=\s*)([0-9]+);?\s*$",
        header, re.M)
    if len(matches) != 1:
        raise ValueError("Cannot identify a unique KernelSU Next manager interface")
    return int(matches[0])


def fetch_manager(output, expected_uapi=5):
    item = select_manager(json.loads(subprocess.check_output([*CURL, LATEST])))
    url = f"https://raw.githubusercontent.com/{REPOSITORY}/{item['version']}/uapi/supercall.h"
    item["uapi"] = release_interface(subprocess.check_output([*CURL, url], text=True))
    if item["uapi"] != expected_uapi:
        raise ValueError(f"Manager {item['version']} requires UAPI {item['uapi']}, "
                         f"but this driver provides UAPI {expected_uapi}")
    target = output / item["name"]
    target.parent.mkdir(parents=True, exist_ok=True)
    # Never expose an unverified download to the artifact uploader.
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        apk = Path(tmp) / "manager.apk"
        subprocess.run([*CURL, item["url"], "-o", apk], check=True)
        verify_manager(apk, item)
        apk.replace(target)
    print(f"Verified KernelSU Next manager {item['version']} ({item['versionCode']})", flush=True)
    return item


if __name__ == "__main__":
    output = Path(sys.argv[1]).resolve()
    item = fetch_manager(output, int(sys.argv[2]) if len(sys.argv) > 2 else 5)
    (output / "manager-source.json").write_text(json.dumps(item, indent=2) + "\n")

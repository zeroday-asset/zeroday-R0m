"""Offline checks for release selection and manager verification."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import ksu_manager as manager


def release(tag="v3.5.0", code=33500):
    return {
        "tag_name": tag, "draft": False, "prerelease": False,
        "assets": [
            {"name": f"KernelSU_Next_{tag}{suffix}_{code}-release.apk",
             "digest": "sha256:" + "a" * 64, "state": "uploaded"}
            for suffix in ("-spoofed", "")
        ],
    }


class ManagerTest(unittest.TestCase):
    def test_select_standard_release(self):
        item = manager.select_manager(release())
        self.assertEqual(item["versionCode"], 33500)
        self.assertEqual(item["url"], manager.RELEASES +
                         "/download/v3.5.0/KernelSU_Next_v3.5.0_33500-release.apk")

    def test_reject_unsupported_releases(self):
        assets = release()["assets"]
        for invalid in (
            release() | {"prerelease": True}, release() | {"draft": True},
            release() | {"assets": assets[:1]}, release() | {"assets": assets * 2},
            release() | {"assets": [assets[1] | {"digest": None}]},
            release("v3.4.1", 33354), release("v3.4.2", 33355),
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                manager.select_manager(invalid)

    def test_original_pin(self):
        data = release("v3.4.2", 33355)
        data["assets"][1]["digest"] = "sha256:" + manager.MIN_DIGEST
        self.assertEqual(manager.select_manager(data)["sha256"], manager.MIN_DIGEST)

    def test_interface_headers(self):
        self.assertEqual(manager.release_interface(
            "static const __u32 KERNEL_SU_UAPI_VERSION = 5;\n"), 5)
        self.assertEqual(manager.release_interface("#define KERNEL_SU_UAPI_VERSION 7"), 7)
        for bad in ("", "#define KERNEL_SU_UAPI_VERSION bogus",
                    "#define KERNEL_SU_UAPI_VERSION 5\n#define KERNEL_SU_UAPI_VERSION 7"):
            with self.assertRaises(ValueError):
                manager.release_interface(bad)

    def test_mismatched_manager_rejected_before_apk_download(self):
        with tempfile.TemporaryDirectory() as tmp, patch("subprocess.check_output",
                side_effect=[json.dumps(release()), "#define KERNEL_SU_UAPI_VERSION 7"]):
            with self.assertRaisesRegex(ValueError, "requires UAPI 7"):
                manager.fetch_manager(Path(tmp), expected_uapi=5)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_apk_checks(self):
        item = manager.select_manager(release())
        signature = ("Verified using v2 scheme (APK Signature Scheme v2): true\n"
                     f"Signer #1 certificate SHA-256 digest: {manager.SIGNER}\n")
        info = ("package: name='com.rifsxd.ksunext' versionCode='33500' "
                "versionName='v3.5.0'\nsdkVersion:'26'\n")
        with tempfile.TemporaryDirectory() as directory:
            apk = Path(directory) / "manager.apk"
            apk.write_bytes(b"fixture")
            with self.assertRaisesRegex(ValueError, "checksum"):
                manager.verify_manager(apk, item)
            item["sha256"] = hashlib.sha256(apk.read_bytes()).hexdigest()
            with patch("subprocess.check_output", side_effect=[signature, info]):
                manager.verify_manager(apk, item)
            for signer, manifest in (
                (signature.replace(manager.SIGNER, "b" * 64), info),
                (signature.replace("true", "false"), info),
                (signature, info.replace("ksunext", "different")),
                (signature, info.replace("33500", "12345")),
                (signature, info.replace("26", "37")),
            ):
                with patch("subprocess.check_output", side_effect=[signer, manifest]):
                    with self.assertRaises(ValueError):
                        manager.verify_manager(apk, item)


if __name__ == "__main__":
    unittest.main()

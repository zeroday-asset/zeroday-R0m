#!/usr/bin/env python3
"""Prepare pinned local inputs; no ROM compilation or publication."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
BASELINE = HERE.parent / "baseline"
LOCK = json.loads((HERE / "inputs.json").read_text())
CURL = ["curl", "--fail", "--location", "--silent", "--show-error",
        "--proto", "=https", "--proto-redir", "=https",
        "--retry", "3", "--max-time", "900"]


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verified(path, digest):
    return path.is_file() and sha(path) == digest


def obtain(path, digest, fetch, check_only=False):
    if verified(path, digest):
        print("Reusing", path, flush=True)
        return
    if check_only:
        raise SystemExit(f"Missing or mismatched cached input: {path}; run prepare first")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        candidate = Path(temp) / "download"
        fetch(candidate)
        if not verified(candidate, digest):
            raise SystemExit(f"Checksum mismatch: {path.name}; no cache entry replaced")
        os.replace(candidate, path)
    print("Verified", path, flush=True)


def download(root, item, relative, check_only):
    dest = root / relative
    obtain(dest, item["sha256"],
           lambda target: subprocess.run([*CURL, item["url"], "-o", str(target)], check=True),
           check_only)
    return dest


def kernel(cache, archive, check_only):
    pin = LOCK["kernel"]
    local = cache / "downloads" / pin["archive"]

    def fetch(dest):
        if archive:
            shutil.copyfile(archive, dest)
        else:
            # GitHub artifact access requires authentication. No token is stored.
            if not shutil.which("gh"):
                raise SystemExit("Supply --kernel-archive or install/authenticate gh")
            with dest.open("wb") as stream:
                subprocess.run(["gh", "api",
                                f"repos/{pin['repository']}/actions/artifacts/{pin['artifact_id']}/zip"],
                               stdout=stream, check=True)

    obtain(local, pin["sha256"], fetch, check_only)
    out = cache / "kernel"
    with zipfile.ZipFile(local) as z:
        expected = pin["files"]
        if sorted(z.namelist()) != sorted(expected):
            raise SystemExit("Unexpected kernel artifact layout")
        for name, size in expected.items():
            if z.getinfo(name).file_size != size:
                raise SystemExit(f"Unexpected size: {name}")
        sources = z.read("kernel-sources.txt").decode()
        config = z.read("kernel.config").decode()
        for line in ("Profile extended", "Driver bundled (33313) UAPI 5"):
            if line not in sources.splitlines():
                raise SystemExit(f"Incompatible kernel: {line}")
        for line in ("CONFIG_KSU_SUSFS=y", "CONFIG_CGROUPS=y", "CONFIG_NET_NS=y"):
            if line not in config.splitlines():
                raise SystemExit(f"Missing required kernel config: {line}")
        # Extract only these four known paths, never arbitrary archive paths.
        for name in expected:
            data = z.read(name)
            dest = out / name
            if dest.is_file() and hashlib.sha256(data).hexdigest() == sha(dest):
                continue
            if check_only:
                raise SystemExit(f"Kernel cache mismatch: {dest}")
            out.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=out, delete=False) as temp:
                temp.write(data)
                temporary = temp.name
            os.replace(temporary, dest)
            dest.chmod(0o644)
    print("Verified previously built extended kernel (no recompilation)", flush=True)


def companions(cache, check_only):
    sys.path.insert(0, str(BASELINE))
    from ksu_manager import verify_manager

    manager = LOCK["manager"]
    root = cache / "companions"
    apk = download(root, manager, manager["name"], check_only)
    verify_manager(apk, manager)
    print("Verified pinned KernelSU Next", manager["version"], flush=True)
    items = json.loads((BASELINE / "companions.json").read_text())
    for item in items:
        path = download(root, item, item["name"], check_only)
        if path.suffix == ".zip":
            with zipfile.ZipFile(path) as z:
                if z.testzip() is not None:
                    raise SystemExit(f"Corrupt companion: {path}")
    metadata = json.dumps([manager, *items], indent=2) + "\n"
    dest = root / "companion-sources.json"
    if check_only:
        if not dest.is_file() or dest.read_text() != metadata:
            raise SystemExit("Companion metadata missing or mismatched")
    else:
        dest.write_text(metadata)
        subprocess.run([sys.executable, str(BASELINE / "verify-recovery.py"),
                        str(root / items[0]["name"]),
                        str(root / "recovery-inspection.json")], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", required=True, type=Path)
    parser.add_argument("--kernel-archive", type=Path)
    parser.add_argument("--kernel-only", action="store_true")
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    cache = args.cache.resolve()
    kernel(cache, args.kernel_archive, args.check_only)
    if not args.kernel_only:
        companions(cache, args.check_only)
        for item in LOCK["assets"]:
            download(cache, item, item["path"], args.check_only)


if __name__ == "__main__":
    main()

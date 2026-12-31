"""Stage a matched legacy ViPER release for the c2s ROM build."""
import hashlib
import json
import os
import shutil
import re
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile


def get(url):
    return subprocess.check_output(["curl", "-fsSL", "--retry", "3", "--proto", "=https", url])


def release(repo):
    return json.loads(get(f"https://api.github.com/repos/likelikeslike/{repo}/releases/latest"))


def asset(repo, info, name, dest):
    url = f"https://github.com/likelikeslike/{repo}/releases/download/{info['tag_name']}/{name}"
    entry, = [a for a in info["assets"] if a["browser_download_url"] == url]
    data = get(url)
    digest = hashlib.sha256(data).hexdigest()
    if entry.get("digest") != "sha256:" + digest:
        raise ValueError(f"Missing or incorrect release digest for {name}")
    dest.write_bytes(data)
    print(digest, url)


def stage(root):
    root.mkdir(parents=True, exist_ok=True)
    cache = os.environ.get("C2S_LOCAL_CACHE_DIR")
    if cache:
        pin = json.loads((Path(__file__).resolve().parent.parent / "local-build/inputs.json").read_text())
        for filename in ("base.apk", "driver.zip"):
            relative = "viper/" + filename
            item, = [x for x in pin["assets"] if x["path"] == relative]
            source = Path(cache) / relative
            with source.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != item["sha256"]:
                    raise ValueError("Cached ViPER input failed SHA-256: " + filename)
            shutil.copyfile(source, root / filename)
    else:
        app = release("ViPER4Android")
        driver = release("ViPERFX_RE")
        version = app["tag_name"]
        if not re.fullmatch(r"2\.1\.[0-9]+", version) or int(version.split(".")[-1]) < 2 or driver["tag_name"] != "v" + version:
            raise ValueError("ViPER releases differ or require compatibility review")
        asset("ViPER4Android", app, f"ViPER4Android-{version}.apk", root / "base.apk")
        asset("ViPERFX_RE", driver, f"ViPER4Android-RE-v{version}.zip", root / "driver.zip")
    with ZipFile(root / "base.apk") as apk:
        apk.getinfo("AndroidManifest.xml")
    with ZipFile(root / "driver.zip") as archive:
        for folder, abi, machine in (("lib", "armeabi-v7a", 40), ("lib64", "arm64-v8a", 183)):
            data = archive.read(f"common/files/libv4a_re_{abi}.so")
            if data[:4] != b"\x7fELF" or int.from_bytes(data[18:20], "little") != machine:
                raise ValueError(f"Invalid driver for {abi}")
            path = root / "vendor" / folder / "soundfx"
            path.mkdir(parents=True, exist_ok=True)
            (path / "libv4a_re.so").write_bytes(data)


if __name__ == "__main__":
    stage(Path(sys.argv[1]))

#!/usr/bin/env python3
"""Plan removal of complete, standalone APK groups by exact manifest package ID."""
import argparse
import json
import pathlib
import re
import subprocess

BASE = pathlib.Path(__file__).parent
PKG = re.compile(r"^package:\s+([A-Za-z0-9_.]+)\s*$", re.M)
ROOTS = (("system", "system/system"), ("system", "system/system/system_ext"),
         ("product", "product"), ("system_ext", "system_ext"))
APP_DIRS = ("app", "priv-app", "preload")
KEYBOARD = "com.touchtype.swiftkey"
PROTECTED_PREFIX = ("com.android.phone", "com.android.server.telecom", "com.android.cellbroadcastservice", "com.google.android.cellbroadcastservice")

def identify(apk):
    result = subprocess.run(["aapt", "dump", "permissions", str(apk)], text=True,
                            capture_output=True)
    match = PKG.search(result.stdout) if result.returncode == 0 else None
    return match.group(1) if match else None

def groups(work):
    seen = set()
    for partition, rel in ROOTS:
        base = work / rel
        if not base.is_dir() or any(p.is_symlink() for p in [base, *base.parents] if p != work and work in p.parents):
            continue
        for sub in APP_DIRS:
            appdir = base / sub
            if not appdir.is_dir() or appdir.is_symlink():
                continue
            for entry in sorted(appdir.iterdir()):
                if entry.is_symlink():
                    continue
                if entry.is_file() and entry.suffix == ".apk":
                    apks = [entry]
                elif entry.is_dir():
                    descendants = list(entry.rglob("*"))
                    if any(p.is_symlink() for p in descendants):
                        continue
                    apks = sorted(p for p in descendants if p.is_file() and p.suffix == ".apk")
                else:
                    continue
                if not apks:
                    continue
                real = entry.resolve()
                if real in seen:
                    continue
                seen.add(real)
                yield partition, entry.relative_to(work / partition).as_posix(), apks

def plan(work, policy, reader=identify):
    targets = set(policy["remove"])
    retain = set(policy["retain"])
    if targets & retain or any(p.startswith(PROTECTED_PREFIX) for p in targets):
        raise ValueError("Policy attempts to remove a protected telephony package")
    observed, blocked, results, unknown = set(), [], [], []
    all_groups = []
    for partition, rel, apks in groups(work):
        ids = {reader(apk) for apk in apks}
        observed.update(x for x in ids if x is not None)
        all_groups.append((partition,rel,ids))
        if None in ids:
            unknown.append(f"{partition}/{rel}")
    alternate_ime = bool(observed.intersection(policy["alternate_ime"]) - targets)
    for partition, rel, ids in all_groups:
        requested = ids.intersection(targets)
        if not requested:
            continue
        if len(ids) != 1 or None in ids:
            blocked.append({"path":f"{partition}/{rel}","packages":sorted(requested),"reason":"shared or unverifiable APK group"})
            continue
        pkg = next(iter(ids))
        if pkg == KEYBOARD and not alternate_ime:
            blocked.append({"path":f"{partition}/{rel}","packages":[pkg],"reason":"no verified alternate keyboard"})
            continue
        if any(c in rel for c in ("\n","\r","\t")):
            raise ValueError("Unexpected package path")
        results.append({"partition":partition,"path":rel,"package":pkg,"description":policy["remove"][pkg]})
    return {"remove":results,"blocked":blocked,"not_found":sorted(targets-observed),
            "retained":policy["retain"],"alternate_ime_found":alternate_ime,
            "unidentified_apk_groups":unknown,
            "note":"APK-only scan; embedded APEX payloads are deliberately not modified or reported as removed."}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("work",type=pathlib.Path)
    parser.add_argument("output",type=pathlib.Path)
    args=parser.parse_args()
    report=plan(args.work.resolve(),json.loads((BASE/"packages.json").read_text()))
    args.output.write_text(json.dumps(report,indent=2)+"\n")
    for item in report["remove"]:
        print("Planned removal:",item["package"],item["partition"]+"/"+item["path"])
    for item in report["blocked"]:
        print("Retained:",item)
    print("Not found as standalone APK:",", ".join(report["not_found"]))

if __name__=="__main__":
    main()

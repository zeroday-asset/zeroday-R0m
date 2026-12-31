#!/usr/bin/env python3
"""Build the opt-in c2s sound collection; never replace existing system sounds."""
import argparse
import array
import concurrent.futures
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request

BASE = pathlib.Path(__file__).parent
CAP = 50 * 1024 * 1024
RATE = 32000
CATEGORIES = ("notifications", "ringtones", "alarms")
CANON = re.compile(r"^[0-9a-f]{40}$")

def blob_hash(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()

def sha256(data):
    return hashlib.sha256(data).hexdigest()

def slug(text):
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")

def verify(row, data):
    if len(data) != row["bytes"] or blob_hash(data) != row["blob"]:
        raise ValueError("Source bytes differ from pinned Git blob: " + row["path"])
    if not data.startswith(b"OggS"):
        raise ValueError("Expected Ogg audio: " + row["path"])

def read_source(row, cache):
    if row["license"] != "CC0-1.0" or not CANON.fullmatch(row["commit"]) or not CANON.fullmatch(row["blob"]):
        raise ValueError("Invalid source manifest")
    cachefile = cache / (row["blob"] + ".ogg")
    if cachefile.exists():
        data = cachefile.read_bytes()
        verify(row, data)
        return data
    url = ("https://raw.githubusercontent.com/" + row["repo"] + "/" + row["commit"] +
           "/" + urllib.parse.quote(row["path"], safe="/"))
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "ArtisanROM-c2s-sound-build"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                if urllib.parse.urlparse(resp.geturl()).hostname != "raw.githubusercontent.com":
                    raise ValueError("Unexpected media redirect")
                data = resp.read(row["bytes"] + 1)
            verify(row, data)
            cachefile.write_bytes(data)
            return data
        except (OSError, TimeoutError):
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)

def decode(data):
    # Mono PCM allows exact content deduplication independent of metadata.
    pcm = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", "pipe:0",
                          "-vn", "-t", "12", "-ac", "1", "-ar", str(RATE),
                          "-f", "s16le", "pipe:1"], input=data, check=True,
                         capture_output=True).stdout
    if not pcm or len(pcm) % 2:
        raise ValueError("Invalid decoded PCM")
    return pcm

def normalise(pcm):
    samples = array.array("h")
    samples.frombytes(pcm)
    if sys.byteorder != "little":
        samples.byteswap()
    peak = max(abs(v) for v in samples)
    if peak == 0:
        raise ValueError("Silent clip")
    # Conservative peak normalisation: do not amplify quiet clips by more than 12 dB.
    gain = min(4.0, 16422 / peak)
    out = array.array("h", (round(v * gain) for v in samples))
    if sys.byteorder != "little":
        out.byteswap()
    return out.tobytes()

def repeat(pcm, on_gap, off_gap, cycles, pulses):
    # Non-melodic repeat patterns made from a single click/bell/alert.
    # Silence gaps are exact and the longest output is capped by caller.
    clip = pcm[:RATE * 2 * 2]
    gap = b"\0" * round(RATE * on_gap) * 2
    pause = b"\0" * round(RATE * off_gap) * 2
    return ((clip + gap) * pulses + pause) * cycles

def encode(pcm, target, title):
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "s16le", "-ar", str(RATE),
                    "-ac", "1", "-i", "pipe:0", "-map_metadata", "-1", "-c:a", "libvorbis",
                    "-q:a", "4", "-metadata", "title=" + title, "-metadata", "artist=Artisan Sound Library",
                    "-y", str(target)], input=pcm, check=True)
    if target.stat().st_size <= 0:
        raise ValueError("Empty Ogg output")

def build(rows, output, cache):
    if output.exists() and any(output.iterdir()):
        raise ValueError("Output directory must be empty")
    output.mkdir(parents=True, exist_ok=True)
    cache.mkdir(parents=True, exist_ok=True)
    seen, records, selected = set(), [], {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        payloads = list(pool.map(lambda r: read_source(r, cache), rows))
    for row, data in zip(rows, payloads):
        pcm = normalise(decode(data))
        digest = sha256(pcm)
        if digest in seen:
            continue
        seen.add(digest)
        title = row["pack"] + " " + pathlib.Path(row["path"]).stem.replace("_", " ").title()
        file = "artisan_" + slug(title) + ".ogg"
        path = output / "notifications" / file
        encode(pcm, path, title)
        records.append({"output": str(path.relative_to(output)), "title": title, "source": row,
                        "transform": "mono, 32 kHz, peak-normalized", "sha256": sha256(path.read_bytes())})
        name = pathlib.Path(row["path"]).stem.lower()
        if (row["pack"] == "AKX" and name in {"alarmed","beeper","doorbell","information_bell","sonar","woodblock","sharp","tech"}) or (row["pack"] == "Kenney Interface" and name in {"bong_001","confirmation_001","error_001","glass_001"}):
            selected[(row["pack"], name)] = (row, pcm)
    for (_, name), (row, pcm) in selected.items():
        for category, params in (("ringtones", (0.25, 1.2, 3, 2)), ("alarms", (0.12, 0.60, 3, 3))):
            audio = repeat(pcm, *params)
            if len(audio) > RATE * 2 * 30:
                raise ValueError("Generated alert exceeds 30 seconds")
            title = ("Ring " if category == "ringtones" else "Alarm ") + row["pack"] + " " + name.replace("_"," ").title()
            file = "artisan_" + slug(title) + ".ogg"
            path = output / category / file
            encode(audio, path, title)
            records.append({"output":str(path.relative_to(output)), "title":title, "source":row,
                            "transform":"non-melodic repeating alert; mono, 32 kHz, peak-normalized",
                            "sha256":sha256(path.read_bytes())})
    manifest = {"format": 1, "count":len(records), "size_cap_bytes":CAP, "files":records}
    (output / "SOURCES.json").write_text(json.dumps(manifest, indent=2) + "\n")
    total = sum(p.stat().st_size for p in output.rglob("*") if p.is_file())
    if total > CAP:
        raise ValueError(f"Sound library {total} bytes exceeds {CAP} byte cap")
    print(f"Artisan sounds: {len(records)} files, {total} bytes (limit {CAP})")
    return manifest

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=pathlib.Path)
    parser.add_argument("--cache", required=True, type=pathlib.Path)
    args = parser.parse_args()
    rows = json.loads((BASE / "sources.json").read_text())
    build(rows, args.output, args.cache)

if __name__ == "__main__":
    main()

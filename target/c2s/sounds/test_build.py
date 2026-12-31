import importlib.util
import pathlib
import tempfile
import unittest
import subprocess
import struct
import json

spec = importlib.util.spec_from_file_location("sounds", pathlib.Path(__file__).with_name("build.py"))
sounds = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sounds)

class SoundTest(unittest.TestCase):
    def test_verified_build_and_dedup(self):
        # A synthetic single-tone audio effect; not a musical work.
        samples = b"".join(struct.pack("<h", (2000 if i % 32 < 16 else -2000)) for i in range(3200))
        data = subprocess.run(["ffmpeg","-v","error","-f","s16le","-ar","32000","-ac","1","-i","pipe:0","-c:a","libvorbis","-f","ogg","pipe:1"], input=samples, capture_output=True, check=True).stdout
        row = {"pack":"AKX","repo":"test/example","commit":"0"*40,"path":"OGG/Beeper.ogg","blob":sounds.blob_hash(data),"bytes":len(data),"license":"CC0-1.0","author":"test","source":"test"}
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d); cache=root/"cache"; cache.mkdir()
            (cache/(row["blob"]+".ogg")).write_bytes(data)
            m=sounds.build([row,row],root/"pack",cache)
            self.assertEqual(m["count"],3)
            self.assertEqual(len(list((root/"pack"/"notifications").glob("*.ogg"))),1)
            self.assertEqual(len(list((root/"pack"/"ringtones").glob("*.ogg"))),1)
            self.assertEqual(len(list((root/"pack"/"alarms").glob("*.ogg"))),1)
            self.assertEqual(json.loads((root/"pack"/"SOURCES.json").read_text())["count"],3)
    def test_hash_and_silence_rejection(self):
        with self.assertRaises(ValueError):
            sounds.verify({"bytes":4,"blob":"0"*40,"path":"bad"},b"abcd")
        with self.assertRaises(ValueError):
            sounds.normalise(b"\0"*20)

if __name__=="__main__":
    unittest.main()

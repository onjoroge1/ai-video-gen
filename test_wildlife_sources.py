import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
import subprocess

from PIL import Image
import wildlife_sources as sources


class Sources(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.photo = self.root / "test.jpg"
        Image.new("RGB", (64, 64), "blue").save(self.photo)
        self.item = dict(file="test.jpg", kind="photo", sha256=sources.digest(self.photo),
                         title="Field", creator="Cam", url="https://example.org/photo",
                         evidence="https://example.org/rights", license="CC BY",
                         terms="https://creativecommons.org/licenses/by/2.0/",
                         changes="cropped", reviewed=True, commercial_edit_ok=True)

    def plan(self, **updates):
        return {"assets": {"field": dict(self.item, **updates)}}

    def test_photo_credit(self):
        shots, text = sources.prepare(self.plan(), self.root)
        self.assertFalse(shots)
        for phrase in ["Field", "Cam", "CC BY", "cropped", self.item["url"], self.item["terms"]]:
            self.assertIn(phrase, text)

    def test_hold(self):
        for update in [dict(reviewed=False), dict(license="CC BY-NC"), dict(file="../x"),
                       dict(terms="https://creativecommons.org/licenses/by-nd/4.0/"),
                       dict(commercial_edit_ok=False), dict(sha256="changed"),
                       dict(shots=[{"observed": "move"}]), dict(creator="")]:
            with self.subTest(update=update), self.assertRaises(ValueError):
                sources.prepare(self.plan(**update), self.root)

    @patch("wildlife_sources.urlopen")
    def test_search_never_clears_a_source(self, request):
        response = MagicMock()
        response.read.return_value = json.dumps({"items": [
            {"id": {"videoId": "clip"}, "snippet": {"title": "x", "channelTitle": "y"}}]})
        request.return_value.__enter__.return_value = response
        self.assertFalse(sources.discover("reef", "test")[0]["reviewed"])
        self.assertIn("videoLicense=creativeCommon", request.call_args.args[0].full_url)

    def test_silent_extract(self):
        path = self.root / "clip.mp4"
        subprocess.run([sources.media.ffmpeg(), "-v", "error", "-f", "lavfi", "-i",
                        "testsrc2=s=128x96:r=24:d=2", "-f", "lavfi", "-i",
                        "sine=duration=2", "-c:v", "libx264", str(path)], check=True)
        shot = dict(window=[.25, 1.25], duration=1, observed="movement")
        m = self.plan(file=path.name, kind="video", sha256=sources.digest(path), shots=[shot])
        sources.export(m, self.root, self.root / "out")
        clip = self.root / "out/shot-000.mp4"
        self.assertAlmostEqual(sources.media.probe_duration(str(clip)), 1, places=2)
        streams = subprocess.check_output([sources.media.ffprobe(), "-v", "error", "-show_entries",
                                           "stream=codec_type", str(clip)])
        self.assertNotIn(b"audio", streams)
        self.assertTrue(clip.with_suffix(".jpg").is_file())
        with self.assertRaises(ValueError):
            sources.export(m, self.root, self.root / "out")
        shot["duration"] = 1.6
        with self.assertRaises(ValueError):
            sources.prepare(m, self.root)


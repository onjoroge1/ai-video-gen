import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.youtube_channels import check_bound
from scripts.youtube_upload import file_sha256
from wildlife_short import realtime_start
from wildlife_review import AGES, WEIGHTS, release, template, plan, learn


def record():
    r = template("abc")
    r.update(reviewer="test fixture", research_url="https://example.org/study",
             footage_url="https://example.org/reference", previous_lesson="Show the pickup",
             sound_evidence="test record", scores=WEIGHTS.copy())
    for field, value in (("passed", True), ("script", 8), ("master_script", 8), ("evidence", "at 1s")):
        r[field] = dict.fromkeys(r[field], value)
    r["scenes"] = [dict(start=0, state_in="paw", state_out="sand", motion_prompt="Drop grub",
                        behavior_note="paws open"),
                   dict(start=2, state_in="sand", state_out="beak", motion_prompt="Collect grub",
                        behavior_note="grip")]
    return r


class ReviewTests(unittest.TestCase):
    def test_boundary(self):
        self.assertEqual(sum(WEIGHTS.values()), 100)
        for n in [89, 90, 94, 95, 100]:
            r = record()
            r["scores"]["physics"] -= 100-n
            if n < 90:
                with self.assertRaises(ValueError):
                    release(r, "abc")
            else:
                self.assertEqual(release(r, "abc")["grade"], "A+" if n >= 95 else "A")

    def test_even_perfect_scores_cannot_override(self):
        for field in record()["passed"]:
            r = record()
            r["passed"][field] = False
            with self.assertRaises(ValueError):
                release(r, "abc")
        for field, value in [("blockers", ["floating"]), ("sha256", "changed"),
                             ("research_url", ""), ("scores", {}), ("sound_evidence", "")]:
            with self.assertRaises(ValueError):
                release(dict(record(), **{field: value}), "abc")

    def test_bad_scores(self):
        for field, key, value in [("script", "hook", 7), ("master_script", "ending", None),
                                  ("scores", "physics", 13), ("scores", "hook", True)]:
            r = record()
            r[field][key] = value
            with self.assertRaises(ValueError):
                release(r, "abc")

    def test_drongo_slowdowns(self):
        for start, stop, length in [(.09, 3.25, 4.4), (.4, 2.45, 2.533), (0, 2.99, 4.8)]:
            with self.assertRaises(ValueError):
                realtime_start({"window": [start, stop]}, 5, length)
        self.assertEqual(realtime_start({"window": [.1, 4]}, 5, 2), .1)
        with self.assertRaises(ValueError):
            realtime_start({}, 5, 6)

    def test_direction_and_transition(self):
        r = record()
        self.assertIn("paws open", plan(r)[0])
        r["scenes"][1]["state_in"] = "paw"
        with self.assertRaises(ValueError):
            plan(r)

    def test_feedback(self):
        u = dict(release(record(), "abc"), sha256="abc", video_id="first")
        self.assertEqual(u["checkpoints_hours"], AGES)
        o = dict(video_id="first", sha256="abc", hours=24, cohort="animals", source="Studio",
                 keep="hook", hypothesis="late proof", next_test="trim", metric="avg_pct",
                 avg_pct=110, events=[dict(second=2, observed="dip")])
        result = learn(u, o, [dict(o, video_id="second", avg_pct=80),
                              dict(o, video_id="third", hours=48, avg_pct=60)])
        self.assertEqual(result["comparison"], {"avg_pct": dict(n=1, delta=30)})
        self.assertEqual(result["events"][0]["scene"]["motion_prompt"], "Collect grub")
        with self.assertRaises(ValueError):
            learn(u, dict(o, sha256="other"), [])

    def test_channel_binding(self):
        channel = "UC" + "x"*22
        with patch.dict(os.environ, YOUTUBE_CHANNEL_ID_WFG=channel):
            self.assertIsNone(check_bound("nature", channel, "Wild Field Guide"))
            self.assertTrue(check_bound("nature", channel, "Other channel"))
            self.assertTrue(check_bound("nature", "UC"+"y"*22, "Wild Field Guide"))

    def test_scheduled_dry_run(self):
        with tempfile.TemporaryDirectory() as base:
            video, review = Path(base)/"video.mp4", Path(base)/"review.json"
            from media_binaries import ffmpeg
            subprocess.run([ffmpeg(), "-v", "error", "-f", "lavfi", "-i",
                            "testsrc2=s=270x480:r=24:d=2.5", "-vf", "scale=1080:1920",
                            "-c:v", "libx264", "-preset", "ultrafast", str(video)], check=True)
            cmd = [sys.executable, str(Path(__file__).parent/"scripts/youtube_upload.py"),
                   "--video", str(video), "--channel", "nature", "--title", "test", "--dry-run",
                   "--publish-at", "2030-01-01T01:00:00Z"]
            self.assertIn(b"HOLD", subprocess.run(cmd, capture_output=True).stderr)
            review.write_text(json.dumps(dict(record(), sha256=file_sha256(video))))
            cmd.extend(["--review", str(review)])
            self.assertIn(b"100/100", subprocess.check_output(cmd))
            video.write_bytes(b"edited")
            self.assertIn(b"HOLD", subprocess.run(cmd, capture_output=True).stderr)

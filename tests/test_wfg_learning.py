import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path

import numpy as np

from wildlife_analytics import DATA, REPORTS, collect, insights, read_snapshots, sync
from wildlife_inspection import scan


class Inspections(unittest.TestCase):
    def test_normal_and_half_speed(self):
        x = np.full((72,128,72), 65, dtype=np.uint8)
        for i in range(72):
            x[i, i:i+24, 25:48] = 180
        self.assertEqual(scan(x, 3)["flags"], [])
        slow = scan(np.repeat(x, 2, axis=0), 6)
        self.assertIn("low_cadence", [i["kind"] for i in slow["flags"]])

    def test_black_and_freeze(self):
        x = np.full((90,128,72), 155, dtype=np.uint8)
        x[30:35] = 0
        self.assertTrue({"black","freeze"} <= {i["kind"] for i in scan(x, 3)["flags"]})

    def test_early_and_late_retention_are_separate(self):
        out = insights([(3, 155), (17, 117.7), (21, 99.4), (24, 80.1), (25, 79.8)], 26, 61.4)
        self.assertEqual(out["metric"], "stayed_pct")
        self.assertEqual(out["retention_3s_pct"], 155)
        self.assertEqual(out["events"][0]["delta_pp"], -19.3)


class Learning(unittest.TestCase):
    def setUp(self):
        self.public = datetime(2026, 12, 15, 20, tzinfo=timezone.utc)
        self.upload = dict(video_id="abc12345678", channel="nature", channel_id="channel",
                           sha256="fixture", inspection={"duration": 24},
                           timeline=[dict(start=0), dict(start=12, motion_prompt="swallow")])
        self.visibility = "public"
        self.empty = False
        self.calls = []

    def get(self, url, **params):
        self.calls.append((url, params))
        if url == DATA+"videos":
            return dict(items=[dict(snippet=dict(channelId="channel", publishedAt=self.public.isoformat()),
                                    status=dict(privacyStatus=self.visibility))])
        self.assertEqual(url, REPORTS)
        self.assertEqual(params["filters"], "video==abc12345678")
        if params.get("dimensions") == "day":
            items = [dict(day=params["endDate"], views=800, engagedViews=500)]
        elif params.get("dimensions") == "elapsedVideoTimeRatio":
            if self.empty:
                return {}
            items = [dict(elapsedVideoTimeRatio=x, audienceWatchRatio=y)
                     for x, y in [(.5,1.1),(.55,.94)]]
        else:
            items = [dict(views=800, engagedViews=500, averageViewDuration=25,
                          averageViewPercentage=104, estimatedMinutesWatched=200,
                          subscribersGained=4, subscribersLost=1)]
        return dict(columnHeaders=[dict(name=k) for k in items[0]], rows=[list(r.values()) for r in items])

    def test_private_early_and_foreign(self):
        for visibility, hours in [("private",100), ("unlisted",200), ("public",23)]:
            self.visibility = visibility
            self.assertEqual(list(collect(self.get, "channel", self.upload,
                                          self.public+timedelta(hours=hours), [])), [])
        with self.assertRaises(ValueError):
            list(collect(self.get, "other", self.upload, self.public, []))
        self.assertTrue(all(url != REPORTS for url, p in self.calls))

    def test_retry_no_duplicate_and_next_episode(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger = Path(folder)/"ledger.json"
            ledger.write_text(json.dumps({"uploads":[self.upload]}))
            self.empty = True
            sync(self.get, "channel", ledger, self.public+timedelta(hours=25))
            self.assertEqual(read_snapshots(ledger)[0]["curve"], [])
            self.empty = False
            for _ in range(2):
                sync(self.get, "channel", ledger, self.public+timedelta(hours=172))
            data = read_snapshots(ledger)
            self.assertEqual(len(data), 4)
            first = next(d for d in data if d["hours"] == 24)
            self.assertEqual(first["end_date"], "2026-12-15")
            self.assertEqual(first["net_subs"], 3)
            self.assertNotIn("stayed_pct", first)
            self.assertEqual(first["events"][0]["scene"]["motion_prompt"], "swallow")
            output = subprocess.check_output([sys.executable, "wildlife_review.py", "template",
                                              str(ledger), "--ledger", str(ledger)])
            self.assertEqual(len(json.loads(output)["youtube_lessons"]), 4)

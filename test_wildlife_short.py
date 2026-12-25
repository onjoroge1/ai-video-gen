import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from PIL import Image

import explainer_pipeline as rf
import wildlife_short as w


class WildlifeTests(unittest.TestCase):
    def test_action_beats_position(self):
        scenes = [{}, {"narration": "The meerkat drops its food."}, {"story_role": "payoff"}, {}]
        self.assertEqual(rf._select_i2v_indices(scenes, "test", "social", 2, nature_short=True), {1, 2})
        self.assertIn(0, rf._select_i2v_indices(scenes, "test", "social", 2))

    def test_budget(self):
        for budget in (0, 1):
            with self.assertRaises(ValueError):
                rf._select_i2v_indices([{"motion_required": True}]*2, "", "social", budget, nature_short=True)

    def test_no_fallback(self):
        for clips in ({}, {0: "bad"}):
            with self.assertRaises(RuntimeError):
                w.check_motion([{"narration": "It swallows."}], clips, lambda _: False)

    def test_known_frame_only(self):
        for value in (True, -1, 1, "../path"):
            with self.assertRaises(ValueError):
                w.end_frame([{"img": "a"}], {"end_frame_scene": value})
        self.assertEqual(w.end_frame([{"img": "a"}], {"end_frame_scene": 0}), "a")

    def test_caption(self):
        self.assertLess(w.caption_y({"story_role": "payoff"}), .3)
        self.assertGreater(w.caption_y({"caption_lane": "bottom"}), .7)
        with TemporaryDirectory() as tmp:
            file = Path(tmp) / "cap.png"
            w.caption("when the bird changes its call", 540, 960, .213, rf._pil_font, file)
            with Image.open(file) as im:
                left, _, right, _ = im.getbbox()
                self.assertGreater(left, 30)
                self.assertLess(right, 480)

    @patch("requests.post")
    @patch.object(rf, "_fal_key", return_value="test")
    def test_kling_request(self, key, send):
        send.return_value.status_code = 400
        send.return_value.text = "mock"
        with TemporaryDirectory() as tmp:
            img = str(Path(tmp) / "a.jpg")
            Image.new("RGB", (90, 160)).save(img)
            rf._animate_one("fal", img, w.direction({"motion_prompt": "Drop grub."}),
                            img+".mp4", 720, 1280, 5, fal_model="kling-v2.5-turbo-pro", end_frame=img)
            body = send.call_args.kwargs["json"]
            self.assertTrue(body["tail_image_url"].startswith("data:image/jpeg"))
            self.assertIn("Drop grub.", body["prompt"])
            self.assertNotIn("restrained", body["prompt"])

"""The Shorts builder, the one-command production and the A-grade uploader working as one flow.

Each came from its own branch; these are the places where they disagreed. No provider or YouTube call.
"""
import argparse
import json
import os
import runpy
import subprocess
import sys
import types

import numpy as np
import pytest
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import make_native_short as mns  # noqa: E402
import produce_fg_short as p  # noqa: E402
import youtube_channels  # noqa: E402
import youtube_upload  # noqa: E402
from media_binaries import ffmpeg  # noqa: E402
from test_wildlife_review import record  # noqa: E402
from wildlife_inspection import inspect  # noqa: E402

META = {"title": "This Eel Never Eats Again 🐟", "description": "An eel.", "tags": ["eel"], "approved": True}


def _args(**over):
    return argparse.Namespace(**{"at": "2030-01-01T20:00:00Z", "replace": None, "accept_draft": False,
                                 "dry_run": True, "review": None, **over})


@pytest.fixture
def job(tmp_path):
    """A job folder holding a real, moving 1080x1920 short.mp4."""
    subprocess.run([ffmpeg(), "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=270x480:r=24:d=2.5",
                    "-vf", "scale=1080:1920", "-c:v", "libx264", "-preset", "ultrafast",
                    str(tmp_path / "short.mp4")], check=True)
    return tmp_path


def _review(job, **over):
    sha = youtube_upload.file_sha256(str(job / "short.mp4"))
    (job / "review.json").write_text(json.dumps(dict(record(), sha256=sha, **over)))


def _youtube_must_not_be_reached():
    raise AssertionError("YouTube reached before the review passed")


# ---- one channel name

def test_production_uses_the_uploaders_own_name_for_wild_field_guide():
    assert youtube_channels.CHANNELS[p.CHANNEL]["title"] == "Wild Field Guide"


def test_translations_ask_for_the_wild_field_guide_token(tmp_path, monkeypatch):
    """fg_localize_short.py through localize_video's real argument parser to the token it picks."""
    asked = []

    def creds(channel):
        asked.append(youtube_channels.CHANNELS[channel]["title"])
        raise SystemExit("stop before YouTube")

    google = {"googleapiclient": {}, "googleapiclient.discovery": {"build": None},
              "googleapiclient.http": {"MediaIoBaseUpload": None}}
    for name, attrs in google.items():
        module = types.ModuleType(name)
        module.__dict__.update(attrs)
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setattr(youtube_upload, "_creds", creds)
    monkeypatch.setattr(sys, "argv", ["fg_localize_short.py", "abcdefghijk", str(tmp_path)])
    monkeypatch.chdir(ROOT)
    with pytest.raises(SystemExit, match="stop before YouTube"):
        runpy.run_path(os.path.join(ROOT, "scripts", "fg_localize_short.py"), run_name="__main__")
    assert asked == ["Wild Field Guide"]


# ---- the A-grade review stands between the build and the upload

def test_upload_without_a_review_stops_before_youtube_and_cannot_be_overridden(job, monkeypatch):
    monkeypatch.setattr(p, "_yt", _youtube_must_not_be_reached)
    rep = p.Report(str(job), {p.REVIEW_RULE: "in a hurry"})
    p.stage_upload(str(job), rep, _args(), META)
    assert rep.blocked == [p.REVIEW_RULE]
    assert "wildlife_review.py template" in rep.data["rules"][p.REVIEW_RULE]["why"]


@pytest.mark.parametrize("spoil", ["score", "edited"])
def test_a_low_score_or_an_edited_video_stops_the_upload(job, monkeypatch, spoil):
    monkeypatch.setattr(p, "_yt", _youtube_must_not_be_reached)
    if spoil == "score":
        _review(job, scores=dict(record()["scores"], physics=0))
    else:
        _review(job)
        with open(job / "short.mp4", "ab") as handle:
            handle.write(b"edited")
    rep = p.Report(str(job), {})
    p.stage_upload(str(job), rep, _args(), META)
    assert rep.blocked == [p.REVIEW_RULE]


def test_a_reviewed_short_passes_the_real_uploader_as_a_dry_run(job, monkeypatch, capfd):
    monkeypatch.setattr(p, "_yt", lambda: None)
    _review(job)
    rep = p.Report(str(job), {})
    p.stage_upload(str(job), rep, _args(), META)
    out = capfd.readouterr().out
    assert rep.blocked == []
    assert rep.data["upload"] == {"dry_run": True, "at": "2030-01-01T20:00:00Z"}
    assert "Wild Field Guide: A+ (100/100)" in out
    assert '"publishAt": "2030-01-01T20:00:00Z"' in out and '"privacyStatus": "private"' in out


def test_naming_no_stage_runs_all_four(tmp_path, monkeypatch):
    ran = []
    monkeypatch.setattr(p, "load_env", lambda: None)
    for name in p.STAGES:
        monkeypatch.setattr(p, f"stage_{name}", lambda *a, name=name: ran.append(name) or META)
    assert p.main([str(tmp_path)]) == 0
    assert ran == ["script", "build", "meta", "upload"]
    with pytest.raises(SystemExit):
        p.main([str(tmp_path), "uplaod"])


# ---- which builder

def _old_builder(tmp_path, monkeypatch, extra=""):
    for name in ("make_native_short.py", "shorts_hook.py"):
        with open(os.path.join(ROOT, "scripts", name), encoding="utf-8") as handle:
            (tmp_path / name).write_text(handle.read() + extra, encoding="utf-8")
    monkeypatch.setattr(p, "OLD_BUILDER_DIR", str(tmp_path))


def test_the_merged_builder_runs_with_the_current_python(tmp_path, monkeypatch):
    monkeypatch.delenv("FG_SHORT_BUILDER", raising=False)
    _old_builder(tmp_path, monkeypatch)
    assert p.builder_problem() == ""
    assert os.path.samefile(p.builder_path(), mns.__file__)
    assert p.PY == sys.executable


def test_a_different_old_builder_stops_the_build_before_it_spends(tmp_path, monkeypatch):
    monkeypatch.delenv("FG_SHORT_BUILDER", raising=False)
    old = tmp_path / "old"
    old.mkdir()
    _old_builder(old, monkeypatch, extra="\n# newer creative standard\n")
    (tmp_path / "spec.json").write_text(json.dumps({"beats": []}))
    monkeypatch.setattr(p.subprocess, "run", lambda *a, **k: pytest.fail("build started"))
    rep = p.Report(str(tmp_path), {})
    p.stage_build(str(tmp_path), rep)
    assert rep.blocked == ["builder"]
    monkeypatch.setenv("FG_SHORT_BUILDER", str(old / "make_native_short.py"))
    assert p.builder_problem() == "" and p.builder_path() == str(old / "make_native_short.py")


# ---- the builder's end card and the uploader's freeze check

def test_the_end_card_does_not_freeze(tmp_path, monkeypatch):
    """A real build from cached stand-in voice and pictures, read by the uploader's frame inspection."""
    monkeypatch.setattr(mns, "_tts", lambda text, voice, out: voice_file)
    voice_file = str(tmp_path / "voice.mp3")
    subprocess.run([ffmpeg(), "-v", "error", "-f", "lavfi", "-i", "anoisesrc=color=pink:d=1.2:a=0.1",
                    voice_file], check=True)
    noise = np.random.default_rng(1).integers(0, 255, (96, 64, 3), dtype=np.uint8)

    def picture(prompt, out):
        Image.fromarray(noise).resize((1024, 1536), Image.BICUBIC).save(out)
        with open(out[:-4] + ".subject.json", "w") as handle:
            json.dump({"box": [250, 450, 780, 1000]}, handle)
        return out

    monkeypatch.setattr(mns, "_picture", picture)
    spec = {"title": "Eel", "headline": "EEL", "style": "Painted.", "cta": "", "end_card": [["FOLLOW"]],
            "end_card_hold": 1.5, "beats": [{"text": "This eel never eats again.", "image": "an eel"}]}
    (tmp_path / "spec.json").write_text(json.dumps(spec))
    package = mns.build(str(tmp_path / "spec.json"))
    report = inspect(package["short"])
    assert report["duration"] == pytest.approx(package["duration"], abs=0.1)
    assert [f for f in report["flags"] if f["kind"] in ("freeze", "low_cadence")] == []


# ---- slowly drifting pictures pass the freeze check; real freezes do not (operator, 2026-12-26)

SMOOTH = os.path.join(ROOT, "simulations", "rain_every_world", "images", "_nofigure", "02_mars.png")


@pytest.fixture(scope="module")
def still_videos(tmp_path_factory):
    """One real generated picture the normal scan reads as frozen: drifting, held still, and stuttering."""
    folder = tmp_path_factory.mktemp("stills")
    shot = {"start": 0.0, "end": 2.0, "image": SMOOTH}
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(mns.sh, "subject_box", lambda path: (256, 384, 768, 1152))
        for name, speed in (("drift", mns.sh.DRIFT_SPEED), ("freeze", 0)):
            patch.setattr(mns.sh, "DRIFT_SPEED", speed)
            mns.sh.render_drawn(mns.sh.frame_drawn([shot]), str(folder / f"{name}.mp4"), str(folder))
    subprocess.run([ffmpeg(), "-v", "error", "-i", str(folder / "drift.mp4"), "-vf", "fps=10,fps=30",
                    str(folder / "stutter.mp4")], check=True)
    return folder


def _kinds(path, stills=()):
    return {flag["kind"] for flag in inspect(path, stills)["flags"]}


def test_a_slow_drift_passes_only_where_the_review_declares_it(still_videos):
    video = still_videos / "drift.mp4"
    assert "freeze" in _kinds(video)
    assert _kinds(video, [[0, 2.0]]) == set()
    late = [f for f in inspect(video, [[0, 0.8]])["flags"] if f["kind"] == "freeze"]
    assert late and all(f["start"] >= 0.75 for f in late)


@pytest.mark.parametrize("name,kind", [("freeze", "freeze"), ("stutter", "low_cadence")])
def test_a_frozen_or_stuttering_picture_is_held_even_when_declared(still_videos, name, kind):
    assert kind in _kinds(still_videos / f"{name}.mp4", [[0, 2.0]])


@pytest.mark.parametrize("bad", [[[1, 0]], [[0]], [["0", 1]], [[0, float("nan")]], [[-1, 2]]])
def test_a_malformed_drift_span_is_refused(still_videos, bad):
    with pytest.raises(ValueError, match="drifting_stills"):
        inspect(still_videos / "drift.mp4", bad)


def test_the_builder_declares_drawn_pictures_and_never_a_moving_clip():
    shots = [{"start": 0.0, "end": 3.1, "motion": "turns"}, {"start": 3.1, "end": 5.0}, {"start": 5.0, "end": 7.25},
             {"start": 7.25, "end": 9.0, "motion": "swims"}, {"start": 9.0, "end": 12.5}]
    assert mns.drifting_stills(shots) == [[3.1, 7.25], [9.0, 12.5]]


@pytest.mark.parametrize("name,held", [("drift", False), ("freeze", True)])
def test_a_built_shorts_spans_reach_the_upload_check_through_the_review_template(
        still_videos, tmp_path, monkeypatch, name, held):
    monkeypatch.setattr(p, "_yt", lambda: None)
    (tmp_path / "short.mp4").write_bytes((still_videos / f"{name}.mp4").read_bytes())
    (tmp_path / "package.json").write_text(json.dumps(
        {"short": str(tmp_path / "short.mp4"), "drifting_stills": [[0.0, 2.0]]}))
    blank = json.loads(subprocess.check_output(
        [sys.executable, os.path.join(ROOT, "wildlife_review.py"), "template", str(tmp_path / "short.mp4")]))
    assert blank["drifting_stills"] == [[0.0, 2.0]]
    filled = dict(record(), sha256=blank["sha256"], drifting_stills=blank["drifting_stills"])
    filled["scenes"][1]["start"] = 1
    (tmp_path / "review.json").write_text(json.dumps(filled))
    rep = p.Report(str(tmp_path), {})
    p.stage_upload(str(tmp_path), rep, _args(), META)
    assert rep.blocked == ([p.REVIEW_RULE] if held else [])
    if held:
        assert "freeze" in rep.data["rules"][p.REVIEW_RULE]["why"]

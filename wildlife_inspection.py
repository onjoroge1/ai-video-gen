"""Offline visual checks for a constant-frame-rate wildlife master."""
import argparse
import json
import subprocess
from pathlib import Path

import numpy as np

from media_binaries import ffmpeg, probe_media


def intervals(mask, minimum):
    edges = np.flatnonzero(np.diff(np.r_[0, mask, 0].astype(int)))
    for a, b in zip(edges[::2], edges[1::2]):
        if b-a >= minimum:
            yield int(a), int(b)


DRIFT_SIZE = (270, 480)     # finer than the 72x128 scan, which rounds a slow drift away
DRIFT_TILE = 30
DRIFT_TILE_CHANGE = .4      # mean grey levels a tile must change between two frames
DRIFT_MIN_TILES = .10       # share of tiles; a caption change alone reached .04, a real drift never fell under .19


def spans(value):
    """The review's drifting_stills: [start, stop] seconds of drawn pictures under a slow camera drift."""
    for span in value:
        if not (len(span) == 2 and all(type(x) in (int, float) for x in span) and 0 <= span[0] < span[1] <= 181):
            raise ValueError("Invalid drifting_stills span")
    return value


def drifting(path, stills, count, seconds):
    """For each pair of frames, whether it lies inside a declared drifting still and the picture really moved.
    A frozen picture changes nothing here, so declaring a span never lets a freeze through."""
    width, height = DRIFT_SIZE
    rows, columns = (height*111//128 - height*14//128)//DRIFT_TILE, width//DRIFT_TILE
    cmd = [ffmpeg(), "-nostdin", "-v", "error", "-xerror", "-i", str(path), "-map", "0:v:0",
           "-vf", f"scale={width}:{height}:flags=area,format=gray", "-vsync", "0", "-f", "rawvideo", "-"]
    result, previous, fps = [], None, count/seconds
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as process:
        while raw := process.stdout.read(width*height):
            top = height*14//128
            frame = np.frombuffer(raw, np.uint8).reshape(height, width)[
                top:top+rows*DRIFT_TILE, :columns*DRIFT_TILE].astype(np.int16)
            if previous is not None:
                i = len(result)
                inside = any(a <= i/fps + 1e-6 and (i+1)/fps <= b + 1e-6 for a, b in stills)
                result.append(inside and (np.abs(frame-previous).reshape(
                    rows, DRIFT_TILE, columns, DRIFT_TILE).mean(axis=(1, 3)) > DRIFT_TILE_CHANGE).mean() > DRIFT_MIN_TILES)
            previous = frame
    if process.returncode or len(result) != count-1:
        raise ValueError("Could not inspect the drifting stills")
    return np.array(result, dtype=bool)


def scan(frames, seconds, drift=None):
    if len(frames) < 2 or not 0 < seconds <= 181:
        raise ValueError("Missing or invalid Short")
    fps = len(frames)/seconds
    # Ignore disclosure and bottom controls. A changed caption can hide a repeat.
    area = frames[:, 14:111].astype(np.int16)
    change = np.abs(np.diff(area, axis=0))
    moving = (change > 4).mean(axis=(1, 2)) > .0008
    if drift is not None:
        moving |= drift
    cuts = np.flatnonzero(change.mean(axis=(1, 2)) > 30)+1
    issues = []
    def flag(kind, a, b, **details):
        issues.append(dict(kind=kind, start=round(a/fps, 3),
                           end=round(min(b/fps, seconds), 3), **details))
    for a, b in intervals(frames.mean(axis=(1, 2)) < 7, 2):
        flag("black", a, b)
    for a, b in intervals(~moving, round(fps*.35)):
        flag("freeze", a, b+1)
    # Rolling cadence measures visually distinct frames, not actual animal velocity.
    window = max(2, round(fps))
    if len(moving) >= window:
        rate = np.convolve(moving.astype(int), np.ones(window), mode="valid")
        for a, b in intervals(rate < min(21, fps*.8), round(.65*fps)):
            flag("low_cadence", a+window//2, b+window//2,
                 min_changes_per_sec=int(rate[a:b].min()))
    for a, b in zip(cuts, cuts[1:]):
        if b-a < fps*.16:
            flag("flash_cut", a, b)
    return dict(frames=len(frames), duration=seconds, fps=round(fps, 3),
                cuts=[round(int(c)/fps, 3) for c in cuts], flags=issues)


def inspect(path, stills=()):
    info = probe_media(str(path))
    if not info["has_video"] or not 0 < info["duration"] <= 181:
        raise ValueError("Expected a decodable Short")
    cmd = [ffmpeg(), "-nostdin", "-v", "error", "-xerror", "-i", str(path),
           "-map", "0:v:0", "-vf", "scale=72:128:flags=area,format=gray",
           "-vsync", "0", "-frames:v", "12001", "-f", "rawvideo", "-"]
    result = subprocess.run(cmd, capture_output=True, timeout=180, check=True)
    frames = np.frombuffer(result.stdout, dtype=np.uint8).reshape(-1, 128, 72)
    if len(frames) > 12000:
        raise ValueError("Too many frames for inspection")
    stills = spans(stills)
    report = scan(frames, info["duration"],
                  drifting(path, stills, len(frames), info["duration"]) if stills and len(frames) > 1 else None)
    report.update(width=info["width"], height=info["height"])
    if (info["width"], info["height"]) != (1080, 1920):
        report["flags"].append(dict(kind="format", start=0, end=info["duration"]))
    return report


def verify(path, review):
    report = inspect(path, review.get("drifting_stills") or ())
    if report["flags"]:
        raise ValueError(f"Repair visual flags before release: {report['flags']}")
    if review["scenes"][-1]["start"] >= report["duration"]:
        raise ValueError("Scene beyond master duration")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("master", type=Path)
    parser.add_argument("--review", type=Path, help="use this review's drifting_stills")
    args = parser.parse_args()
    declared = json.loads(args.review.read_text()).get("drifting_stills") or () if args.review else ()
    print(json.dumps(inspect(args.master, declared), indent=2))

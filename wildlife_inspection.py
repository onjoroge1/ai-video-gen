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


def scan(frames, seconds):
    if len(frames) < 2 or not 0 < seconds <= 181:
        raise ValueError("Missing or invalid Short")
    fps = len(frames)/seconds
    # Ignore disclosure and bottom controls. A changed caption can hide a repeat.
    area = frames[:, 14:111].astype(np.int16)
    change = np.abs(np.diff(area, axis=0))
    moving = (change > 4).mean(axis=(1, 2)) > .0008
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


def inspect(path):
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
    report = scan(frames, info["duration"])
    report.update(width=info["width"], height=info["height"])
    if (info["width"], info["height"]) != (1080, 1920):
        report["flags"].append(dict(kind="format", start=0, end=info["duration"]))
    return report


def verify(path, review):
    report = inspect(path)
    if report["flags"]:
        raise ValueError(f"Repair visual flags before release: {report['flags']}")
    if review["scenes"][-1]["start"] >= report["duration"]:
        raise ValueError("Scene beyond master duration")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("master", type=Path)
    print(json.dumps(inspect(parser.parse_args().master), indent=2))

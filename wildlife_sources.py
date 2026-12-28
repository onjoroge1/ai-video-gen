"""Local, reviewed media for ReelForge wildlife Shorts. No provider spend."""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from PIL import Image
import media_binaries as media
import wildlife_short as wildlife


def discover(query, api_key):
    """Search metadata only. YouTube CC results still need a rights review."""
    params = dict(part="snippet", type="video", videoLicense="creativeCommon",
                  maxResults=15, q=query)
    request = Request("https://www.googleapis.com/youtube/v3/search?" + urlencode(params),
                      headers={"X-Goog-Api-Key": api_key})
    with urlopen(request, timeout=20) as response:
        items = json.load(response)["items"]
    return [dict(title=i["snippet"]["title"], creator=i["snippet"]["channelTitle"],
                 url="https://www.youtube.com/watch?v=" + i["id"]["videoId"],
                 kind="video", reviewed=False) for i in items]


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def validate(asset, root):
    for key in ("creator", "title", "url", "license", "evidence", "changes", "file"):
        if not isinstance(asset.get(key), str) or not asset[key].strip():
            raise ValueError("Missing " + key)
    if asset.get("reviewed") is not True or asset.get("commercial_edit_ok") is not True:
        raise ValueError("Require human review and commercial edit rights")
    if asset["license"] not in ("CC BY", "CC0", "public domain", "written permission", "stock"):
        raise ValueError("Unsupported license")
    for key in ("url", "evidence"):
        u = urlsplit(asset[key])
        if u.scheme != "https" or not u.hostname:
            raise ValueError("Expected HTTPS " + key)
    if asset["license"] == "CC BY":
        u = urlsplit(asset.get("terms", ""))
        if (u.netloc != "creativecommons.org" or u.scheme != "https"
                or not re.fullmatch(r"/licenses/by/(1[.]0|2[.]0|2[.]5|3[.]0|4[.]0)/?", u.path)):
            raise ValueError("Missing CC BY terms")
    path = (root / asset["file"]).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError("Need local media inside project")
    if digest(path) != asset.get("sha256"):
        raise ValueError("Source changed. Repeat review")
    if asset["kind"] == "photo":
        with Image.open(path) as image:
            image.verify()
    elif asset["kind"] == "video":
        if path.suffix.lower() not in (".mov", ".mp4", ".webm", ".mkv"):
            raise ValueError("Expected a local movie")
        info = media.probe_media(str(path))
        if not info["has_video"] or info["duration"] <= 0:
            raise ValueError("Missing video stream")
    else:
        raise ValueError("Unknown media type")
    return path


def prepare(manifest, root):
    credits, scenes = [], []
    for key, item in manifest["assets"].items():
        path = validate(item, root)
        credits.append(f'{item["title"]} — {item["creator"]} ({item["license"]})\n'
                       f'{item["url"]}\n{item.get("terms", item["evidence"])}\n'
                       f'Changes: {item["changes"]}')
        if item["kind"] == "video" and not item.get("shots"):
            raise ValueError("Select an observed window before including a video")
        for shot in item.get("shots", []):
            if item["kind"] != "video" or not shot.get("observed", "").strip():
                raise ValueError("A motion shot needs observed action in a video")
            scene = dict(source=key, motion_required=True, behavior_note=shot["observed"],
                         wildlife_window=shot["window"], duration=shot["duration"])
            wildlife.realtime_start(wildlife.shot_options(scene),
                                    media.probe_duration(str(path)), shot["duration"])
            scenes.append(scene)
    if not credits:
        raise ValueError("Empty source list")
    return scenes, "\n\n".join(credits)


def export(manifest, root, out):
    scenes, credits = prepare(manifest, root)
    if out.exists() and any(out.iterdir()):
        raise ValueError("Choose a new output folder for this cut")
    out.mkdir(parents=True, exist_ok=True)
    for i, scene in enumerate(scenes):
        source = root / manifest["assets"][scene["source"]]["file"]
        target = out / f"shot-{i:03d}.mp4"
        subprocess.run([media.ffmpeg(), "-nostdin", "-v", "error", "-xerror", "-n",
                        "-ss", str(scene["wildlife_window"][0]), "-i", str(source),
                        "-t", str(scene["duration"]), "-map", "0:v:0", "-an",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(target)],
                       check=True, timeout=300)
        if media.probe_duration(str(target)) + .05 < scene["duration"]:
            raise ValueError("Incomplete real-time extract")
        scene["file"] = target.name
        scene["sha256"] = digest(target)
        # Show start, middle and end context for manual screening, never auto-approve.
        step = 12 / scene["duration"]
        subprocess.run([media.ffmpeg(), "-nostdin", "-v", "error", "-n", "-i", str(target),
                        "-vf", f"fps={step}:round=up,scale=256:144:force_original_aspect_ratio=decrease,"
                        "pad=256:144:(ow-iw)/2:(oh-ih)/2,tile=4x3", "-frames:v", "1",
                        str(target.with_suffix(".jpg"))], check=True, timeout=90)
        scene["source_window"] = scene.pop("wildlife_window")
    (out / "credits.txt").write_text(credits, encoding="utf-8")
    (out / "shots.json").write_text(json.dumps(scenes, indent=2), encoding="utf-8")


if __name__ == "__main__":
    import os
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--search")
    group.add_argument("--manifest", type=Path)
    parser.add_argument("--out", type=Path, default=Path("reviewed"))
    args = parser.parse_args()
    if args.search:
        print(json.dumps(discover(args.search, os.environ["YOUTUBE_API_KEY"]), indent=2))
    else:
        export(json.loads(args.manifest.read_text(encoding="utf-8")),
               args.manifest.resolve().parent, args.out)


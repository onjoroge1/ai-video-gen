"""Nature Short decisions shared by generated and pre-rendered shots."""
import re
import math

from PIL import Image, ImageDraw

# Explicit storyboard flags take precedence over the narration fallback.
_ACTION = re.compile(
    r"\b(?:bite|bites|bit|eats?|ate|chew|swallow|launch|snap|strike|jump|drop|"
    r"steal|stole|grab|pick up|kick|escape|flee|run|ran|fly|flies|attack|catch|"
    r"dropped|dropping|running|biting|flying|fled|stolen|stealing|ate|snapped|grabbed|gulp|chase|pluck|pounce|snatch|bolt|swoop)(?:s|ed|ing)?\b", re.I)


def required(scene):
    if "motion_required" in scene:
        return scene["motion_required"] is True
    return (scene.get("end_frame_scene") is not None or
            scene.get("story_role") in ("reveal", "payoff", "climax") or
            bool(_ACTION.search(str(scene.get("narration", "")))))


def select(scenes, target, budget):
    critical = [i for i, scene in enumerate(scenes) if required(scene)]
    if len(critical) > budget:
        raise ValueError(f"Need {len(critical)} action clips, budget allows {budget}")
    picks = set(critical)
    for i in [0, len(scenes)-1, *range(len(scenes))]:
        if len(picks) >= min(target, budget, len(scenes)):
            break
        picks.add(i)
    return frozenset(picks)


def end_frame(rows, scene):
    """Use only an existing scene asset. Never accept a model-supplied path."""
    index = scene.get("end_frame_scene")
    if index is None:
        return None
    if type(index) is not int or not 0 <= index < len(rows):
        raise ValueError("end_frame_scene must index a usable scene (zero-based)")
    return rows[index]["img"]


def direction(scene):
    action = scene.get("motion_prompt") or scene.get("narration", "")
    return (f"Wildlife action. Real-time documentary, no slow motion or drifting zoom. "
            f"{action} "
            f"Observed movement: {scene.get('behavior_note') or 'natural acceleration and recovery'}. "
            f"Start: {scene.get('state_in') or 'match reference'}. "
            f"End: {scene.get('state_out') or 'visible result'}. "
            "One continuous take. Preserve anatomy and object identity. Show contact, "
            "weight transfer and habitat response. "
            f"{scene.get('image_prompt', '')}")[:900]


def realtime_start(shot, source, duration):
    start, stop = shot.get("window", (0, source))
    if not (all(math.isfinite(v) for v in (start, stop, source, duration))
            and 0 <= start < stop <= source + 1e-6 and duration > 0):
        raise ValueError("Invalid wildlife source window")
    if duration > stop - start + 1e-6:
        raise ValueError("Insufficient real-time footage. Trim narration or supply another shot.")
    return start


def check_transitions(scenes):
    """Legacy drafts without state notes are allowed. Reviewed plans require every state."""
    if not any("state_in" in s or "state_out" in s for s in scenes):
        return
    previous = None
    for i, scene in enumerate(scenes, 1):
        for field in ("state_in", "state_out"):
            if not isinstance(scene.get(field), str) or not scene[field].strip():
                raise ValueError(f"Scene {i} needs {field}")
        if previous and previous != scene["state_in"] and scene.get("transition") not in ("replay", "time_jump"):
            raise ValueError(f"State mismatch before scene {i}")
        previous = scene["state_out"]


def caption_y(scene):
    lane = scene.get("caption_lane")
    if lane is None:
        lane = "top" if required(scene) else "bottom"
    return {"top": .213, "middle": .475, "bottom": .715}[lane]


def caption(text, width, height, y, font, path):
    """Keep captions inside a portrait safe area with space for player controls."""
    im = Image.new("RGBA", (width, height))
    draw = ImageDraw.Draw(im)
    parts = text.split()
    if not parts:
        raise ValueError("Missing caption text")
    stroke = max(1, height // 345)
    candidates = [" ".join(parts)] + [
        " ".join(parts[:i]) + "\n" + " ".join(parts[i:]) for i in range(1, len(parts))]
    for size in range(max(10, int(height*.039)), 9, -2):
        face = font(size)
        def box(line):
            return draw.multiline_textbbox((0, 0), line, font=face, align="center",
                                           stroke_width=stroke)
        fitting = [(t, box(t)) for t in candidates]
        fitting = [(t, b) for t, b in fitting if b[2]-b[0] <= .80*width]
        if fitting:
            break
    if not fitting:
        raise ValueError("Caption exceeds safe width")
    line, (l, top, r, bottom) = min(fitting, key=lambda p: (p[0].count("\n"), p[1][2]-p[1][0]))
    draw.multiline_text((int(width*.47-(l+r)/2), int(height*y-(top+bottom)/2)),
                        line, font=face, fill="white", align="center",
                        stroke_width=stroke, stroke_fill="#171716")
    im.save(path)


def check_motion(scenes, clips, valid):
    missing = [i+1 for i,s in enumerate(scenes)
               if required(s) and (not clips.get(i) or not valid(clips[i]))]
    if missing:
        raise RuntimeError(f"Missing action footage in scenes {missing}. Review before rendering.")


def badge(text, width, height, font, path):
    image = Image.new("RGBA", (width, height))
    draw = ImageDraw.Draw(image)
    draw.text((width*.47, height*.069), text, anchor="mm", font=font(round(height*.017)),
              stroke_width=2, stroke_fill="#151819", fill="#f7f5ec")
    image.save(path)


def shot_options(scene):
    opts = {"realtime_version": 1, "caption_lane": scene.get("caption_lane"), "motion_required": required(scene)}
    for field in ("window", "crop", "label"):
        if scene.get("wildlife_" + field) is not None:
            opts[field] = scene["wildlife_" + field]
    return opts

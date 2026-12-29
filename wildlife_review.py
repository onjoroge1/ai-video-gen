"""Offline WFG production record. Human findings remain explicit, never inferred from a score."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import median
from urllib.parse import urlparse

from wildlife_short import check_transitions, direction

WEIGHTS = dict(beauty=5, physics=12, behavior=10, continuity=8, environment=5,
               hook=10, story=10, pacing=10, payoff=8, audio=7, narration=5,
               editing=5, science=5)
SCRIPT = "hook curiosity story clarity accuracy pacing_voice visual_proof ending subscribe".split()
CHECKS = ("anatomy physics real_time payoff facts continuity sound_identity rights "
          "muted audio_only phone_sync disclosure owner_authorized").split()
AGES = (24, 48, 72, 168)
METRICS = ("views", "engaged_views", "stayed_pct", "avg_seconds", "avg_pct",
           "retention_3s_pct", "watch_hours", "net_subs")


def template(sha):
    return dict(sha256=sha, reviewer="", research_url="", footage_url="", sound_evidence="",
                previous_lesson="", scenes=[dict(start=0, narration="", motion_prompt="",
                                                behavior_note="", state_in="", state_out="")],
                script=dict.fromkeys(SCRIPT), master_script=dict.fromkeys(SCRIPT),
                scores=dict.fromkeys(WEIGHTS), evidence=dict.fromkeys(WEIGHTS, ""),
                passed=dict.fromkeys(CHECKS), blockers=[])


def require(ok, message):
    if not ok:
        raise ValueError(message)


def filled(value):
    return isinstance(value, str) and value.strip().lower() not in ("", "pending", "tbd", "unknown")


def number(x):
    return type(x) in (int, float) and math.isfinite(x)


def plan(r):
    for field in ("research_url", "footage_url"):
        url = urlparse(r[field])
        require(url.scheme in ("http", "https") and url.hostname, field)
    require(filled(r["previous_lesson"]), "Record the previous lesson or first episode rationale")
    rows = r["scenes"]
    require(rows and rows[0]["start"] == 0, "Timeline must start at zero")
    previous = -1
    for row in rows:
        require(number(row["start"]) and row["start"] > previous, "Invalid scene order")
        previous = row["start"]
        for key in ("behavior_note", "motion_prompt", "state_in", "state_out"):
            require(filled(row[key]), f"Missing {key} at {previous}s")
    check_transitions(rows)
    return [direction(s) for s in rows]


def release(r, sha):
    require(r["sha256"] == sha, "Master changed. Re-review the exact video.")
    plan(r)
    for key in ("reviewer", "sound_evidence"):
        require(filled(r[key]), key)
    require(r["blockers"] == [], "Resolve critical defects")
    for key in CHECKS:
        require(r["passed"].get(key) is True, f"Unverified check: {key}")
    for stage in ("script", "master_script"):
        for key in SCRIPT:
            value = r[stage].get(key)
            require(type(value) is int and 8 <= value <= 10, f"{stage}.{key} needs 8–10")
    score = 0
    for key, limit in WEIGHTS.items():
        value = r["scores"].get(key)
        require(type(value) is int and 0 <= value <= limit, f"Invalid {key} score")
        require(filled(r["evidence"].get(key)), f"Missing evidence for {key}")
        score += value
    require(score >= 90, f"{score}/100 is below A")
    return dict(score=score, grade="A+" if score >= 95 else "A",
                review_sha256=hashlib.sha256(json.dumps(r, sort_keys=True).encode()).hexdigest(),
                checkpoints_hours=AGES, timeline=[{k: s.get(k) for k in ("start", "motion_prompt", "narration")}
                                                  for s in r["scenes"]])


def check_master(r, sha, path):
    from wildlife_inspection import verify
    result = release(r, sha)
    result["inspection"] = verify(path, r)
    return result


def learn(upload, observation, history):
    """Compare Studio observations at equal ages. No imputation or causal attribution."""
    o = observation
    require(o["hours"] in AGES and o["video_id"] == upload["video_id"]
            and o["sha256"] == upload["sha256"], "Wrong release, master or checkpoint")
    for key in ("cohort", "source", "keep", "hypothesis", "next_test"):
        require(filled(o[key]), key)
    require(o["metric"] in METRICS, "Choose a target metric")
    peers = [x for x in history if x["hours"] == o["hours"] and x["cohort"] == o["cohort"]
             and x["video_id"] != o["video_id"]][-10:]
    comparison = {}
    for key in METRICS:
        value = o.get(key)
        if value is None:
            continue
        require(number(value) and (value >= 0 or key == "net_subs")
                and (key != "stayed_pct" or value <= 100), key)
        sample = [x[key] for x in peers if number(x.get(key))]
        comparison[key] = dict(n=len(sample), delta=value-median(sample) if sample else None)
    require(comparison, "No measured metrics yet")
    events = []
    for event in o.get("events", []):
        sec = event["second"]
        require(number(sec) and sec >= 0 and filled(event["observed"]), "Invalid retention event")
        scene = next(s for s in reversed(upload["timeline"]) if s["start"] <= sec)
        events.append(dict(event, scene=scene))
    return dict(o, events=events, comparison=comparison)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["template", "plan", "check", "learn"])
    ap.add_argument("file", type=Path, help="MP4 for template/check, review for plan, Studio JSON for learn")
    ap.add_argument("--review", type=Path)
    ap.add_argument("--ledger", type=Path, default=Path(__file__).parent / "jobs/yt/upload_ledger.json")
    ap.add_argument("--sources", type=Path, help="Optional local rights manifest for plan/check")
    args = ap.parse_args()
    if args.sources:
        if args.action not in ("plan", "check"):
            ap.error("--sources applies to plan and check")
        from wildlife_sources import prepare
        prepare(json.loads(args.sources.read_text(encoding="utf-8")), args.sources.resolve().parent)
    journal = args.ledger.with_name("wfg_lessons.jsonl")
    if args.action == "learn":
        observation = json.loads(args.file.read_text())
        uploads = json.loads(args.ledger.read_text())["uploads"]
        upload = next((u for u in uploads if u["video_id"] == observation["video_id"]
                       and u.get("channel") == "nature"), None)
        require(upload and upload.get("timeline"), "Missing reviewed WFG upload")
        history = [json.loads(line) for line in journal.read_text().splitlines()] if journal.exists() else []
        require(not any(x["video_id"] == observation["video_id"] and x["hours"] == observation["hours"]
                        for x in history), "Checkpoint already recorded")
        result = learn(upload, observation, history)
        with journal.open("a", encoding="utf-8") as out:
            print(json.dumps(result), file=out)
    elif args.action == "plan":
        result = plan(json.loads(args.file.read_text()))
    else:
        with args.file.open("rb") as handle:
            digest = hashlib.sha256()
            for block in iter(lambda: handle.read(1048576), b""):
                digest.update(block)
        sha = digest.hexdigest()
        if args.action == "check":
            require(args.review, "Specify --review")
            result = check_master(json.loads(args.review.read_text()), sha, args.file)
        else:
            result = template(sha)
            from wildlife_analytics import read_snapshots
            samples = sorted(args.ledger.with_name("wfg_studio_samples").glob("*.json"),
                             key=lambda f: f.stat().st_mtime)
            if samples:
                result["studio_samples"] = [json.loads(f.read_text()) for f in samples[-4:]]
            automatic = read_snapshots(args.ledger)
            if automatic:
                result["youtube_lessons"] = [
                    {key: row[key] for key in ("video_id", "hours", "start_date", "end_date",
                                              "engaged_views", "avg_pct", "hypothesis", "next_test",
                                              "events", "metric", "comparison")}
                    for row in automatic[-4:]]
            if journal.exists():
                recent = [json.loads(line) for line in journal.read_text().splitlines() if line.strip()]
                result["recent_lessons"] = [
                    {key: row[key] for key in ("video_id", "hours", "keep", "hypothesis",
                                               "next_test", "metric", "comparison")}
                    for row in recent[-4:]]
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()


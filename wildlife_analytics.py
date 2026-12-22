"""Read-only WFG analytics worker. All checkpoint times start at public release."""
import argparse
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from wildlife_review import AGES, learn, number, require

PACIFIC = ZoneInfo("America/Los_Angeles")
DATA = "https://www.googleapis.com/youtube/v3/"
REPORTS = "https://youtubeanalytics.googleapis.com/v2/reports"
TOTALS = ("views,engagedViews,averageViewDuration,averageViewPercentage,"
          "estimatedMinutesWatched,subscribersGained,subscribersLost")


def connect():
    from dotenv import load_dotenv
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import AuthorizedSession
    load_dotenv(Path(__file__).parent / ".env")
    from scripts.youtube_channels import check_bound
    creds = Credentials(None, refresh_token=os.environ["YOUTUBE_OAUTH_REFRESH_TOKEN_WFG"],
                        client_id=os.environ["YOUTUBE_OAUTH_CLIENT_ID"],
                        client_secret=os.environ["YOUTUBE_OAUTH_CLIENT_SECRET"],
                        token_uri="https://oauth2.googleapis.com/token",
                        scopes=["https://www.googleapis.com/auth/youtube.readonly",
                                "https://www.googleapis.com/auth/yt-analytics.readonly"])
    session = AuthorizedSession(creds)

    def get(url, **params):
        response = session.get(url, params=params, timeout=30)
        if response.status_code != 200:
            raise RuntimeError(f"YouTube HTTP {response.status_code}")
        return response.json()

    channels = get(DATA+"channels", part="snippet", mine="true")["items"]
    require(len(channels) == 1, "Select exactly one channel")
    c = channels[0]
    refusal = check_bound("nature", c["id"], c["snippet"]["title"])
    require(not refusal, refusal)
    return get, c["id"]


def rows(get, params, metrics, **extra):
    report = get(REPORTS, **params, metrics=metrics, **extra)
    keys = [c["name"] for c in report.get("columnHeaders", [])]
    return [dict(zip(keys, row, strict=True)) for row in report.get("rows", [])]


def insights(points, duration, stayed=None):
    """Input is seconds and absolute watch percentage. Rewatching can exceed 100%."""
    points = sorted(points)
    require(all(number(t) and 0 <= t <= duration and number(p) and p >= 0 for t, p in points),
            "Invalid retention series")
    events = []
    for (a, p), (b, q) in zip(points, points[1:]):
        if 0 < b-a <= 3.01 and abs(p-q) >= 3:
            events.append(dict(second=b, from_second=a, delta_pp=round(q-p, 2),
                               observed=f"{p:.1f}% to {q:.1f}%"))
    events.sort(key=lambda x: abs(x["delta_pp"]), reverse=True)
    result = dict(events=events[:5], keep="Keep the comparison window and episode format fixed",
                  hypothesis="Insufficient localized evidence", next_test="Collect more observations",
                  metric="avg_pct")
    if stayed is not None and stayed < 80:
        result.update(hypothesis="The opening may be unclear to feed viewers",
                      next_test="Change only the opening to show contact immediately", metric="stayed_pct")
    elif events:
        e = events[0]
        result.update(hypothesis=f"Review the edit around {e['second']:.2f}s",
                      next_test="Trim the lead-in to this beat" if e["delta_pp"] < 0
                      else "Try this clue earlier while keeping runtime fixed")
    if points:
        t, p = min(points, key=lambda pair: abs(pair[0]-3))
        if abs(t-3) <= .5:
            result.update(retention_3s_pct=p, sampled_second=t)
    return result


def studio_sample(snapshot, ledger):
    """Historical, manually observed figures never enter age-matched API cohorts."""
    vid = snapshot["video_id"]
    require(re.fullmatch(r"[A-Za-z0-9_-]{11}", vid), "Invalid video ID")
    require(0 < snapshot["duration"] <= 181 and snapshot["window"].strip(), "Specify reporting period")
    stayed = snapshot.get("stayed_pct")
    require(stayed is None or number(stayed) and 0 <= stayed <= 100, "Invalid stayed percentage")
    result = dict(snapshot, source="Studio manual observation")
    result.update(insights(snapshot["points"], snapshot["duration"], stayed))
    if snapshot.get("views", 100) < 100:
        result.update(hypothesis="Small sample", next_test="Wait for more data")
    folder = ledger.with_name("wfg_studio_samples")
    folder.mkdir(exist_ok=True)
    file = folder / (vid + ".json")
    tmp = file.with_suffix(".tmp")
    tmp.write_text(json.dumps(result, allow_nan=False))
    tmp.replace(file)
    return result


def collect(get, channel, upload, now, history):
    vid = upload["video_id"]
    require(re.fullmatch(r"[A-Za-z0-9_-]{11}", vid), "Invalid video ID")
    require(upload["channel_id"] == channel, "Wrong ledger channel")
    duration = upload["inspection"]["duration"]
    require(number(duration) and 0 < duration <= 181, "Invalid runtime")
    completed = {x["hours"] for x in history if x["video_id"] == vid
                 and x["sha256"] == upload["sha256"] and x.get("curve")}
    if completed == set(AGES):
        return
    items = get(DATA+"videos", id=vid, part="snippet,status")["items"]
    if not items or items[0]["status"]["privacyStatus"] != "public":
        return
    snippet = items[0]["snippet"]
    require(snippet["channelId"] == channel, "Wrong video owner")
    published = datetime.fromisoformat(snippet["publishedAt"].replace("Z", "+00:00"))
    start = published.astimezone(PACIFIC)
    for hours in AGES:
        deadline = published+timedelta(hours=hours)
        if now < deadline or hours in completed:
            continue
        # YouTube reports by Pacific day. Never include a partial later day in an earlier slot.
        end = deadline.astimezone(PACIFIC).date()-timedelta(days=1)
        if end < start.date():
            continue
        params = dict(ids="channel==MINE", filters="video=="+vid,
                      startDate=start.date().isoformat(), endDate=end.isoformat())
        days = rows(get, params, "views,engagedViews", dimensions="day")
        if not days or max(d["day"] for d in days) < params["endDate"]:
            continue
        totals = rows(get, params, TOTALS)
        if not totals or not totals[0]["engagedViews"]:
            continue
        total = totals[0]
        if total["views"] != sum(x["views"] for x in days):
            continue
        curve = rows(get, params, "audienceWatchRatio", dimensions="elapsedVideoTimeRatio")
        points = sorted((round(x["elapsedVideoTimeRatio"]*duration, 3),
                         round(x["audienceWatchRatio"]*100, 2)) for x in curve)
        data = insights(points, duration)
        if total["engagedViews"] < 100:
            data.update(hypothesis="Small sample", next_test="Wait for more engaged views")
        bucket = "21-25" if 21 <= duration <= 25 else str(int(duration//5)*5)+"s band"
        observation = dict(data, video_id=vid, sha256=upload["sha256"], hours=hours,
                           source="YouTube Analytics API / completed Pacific days",
                           cohort=f"WFG {bucket} PT release hour {start.hour}",
                           published_at=published.isoformat(), collected_at=now.isoformat(),
                           start_date=params["startDate"], end_date=params["endDate"],
                           views=total["views"], engaged_views=total["engagedViews"],
                           avg_seconds=total["averageViewDuration"], avg_pct=total["averageViewPercentage"],
                           watch_hours=total["estimatedMinutesWatched"]/60,
                           net_subs=total["subscribersGained"]-total["subscribersLost"], curve=points)
        earlier = [x for x in history if x["published_at"] < observation["published_at"]]
        yield learn(upload, observation, earlier)


def read_snapshots(ledger):
    files = ledger.with_name("wfg_analytics").glob("*.json")
    return sorted([json.loads(f.read_text()) for f in files], key=lambda x: (x["published_at"], x["hours"]))


def sync(get, channel, ledger, now):
    folder = ledger.with_name("wfg_analytics")
    folder.mkdir(exist_ok=True)
    history = read_snapshots(ledger)
    failures = []
    for upload in json.loads(ledger.read_text())["uploads"]:
        if upload.get("channel") != "nature" or "inspection" not in upload:
            continue
        try:
            for result in collect(get, channel, upload, now, history):
                target = folder / f"{result['video_id']}-{result['hours']}.json"
                tmp = target.with_suffix(f".{os.getpid()}.tmp")
                tmp.write_text(json.dumps(result, allow_nan=False))
                tmp.replace(target)
                print(target.name, "ready" if result["curve"] else "retention pending")
        except Exception as exc:
            failures.append((upload.get("video_id"), type(exc).__name__))
    if failures:
        raise RuntimeError(f"Collection incomplete: {failures}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ledger", type=Path, default=Path(__file__).parent / "jobs/yt/upload_ledger.json")
    ap.add_argument("--watch", action="store_true", help="repeat hourly on a persistent worker")
    ap.add_argument("--studio-sample", type=Path, help="Import an older Studio snapshot separately")
    args = ap.parse_args()
    if args.studio_sample:
        print(json.dumps(studio_sample(json.loads(args.studio_sample.read_text()), args.ledger), indent=2))
        return
    while True:
        try:
            get, channel = connect()
            sync(get, channel, args.ledger, datetime.now(timezone.utc))
        except Exception as exc:
            if not args.watch:
                raise
            print("Analytics retry in one hour", type(exc).__name__, flush=True)
        if not args.watch:
            return
        time.sleep(3600)


if __name__ == "__main__":
    main()

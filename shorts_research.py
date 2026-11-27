"""
Shorts Research — one-off adaptation of the YouTube research pipeline for
SHORT-FORM videos (Shorts, <= ~60s) instead of long-form.

Reuses youtube_api primitives (search_videos, get_video_details) but:
  - KEEPS only Shorts (duration <= MAX_SHORT_SECONDS) instead of filtering them out
  - Ranks by raw views and views-to-subscriber ratio (cross-channel virality)
  - Fetches subscriber counts to compute an outlier signal

Outputs JSON to stdout; logs to stderr.
"""
from __future__ import annotations

import sys
import json
import logging
import time
import statistics
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Make `youtube_research.*` resolve to this directory when the script is run
# directly (`python shorts_research.py`). Under the backend this is already done
# by app/pipeline/_paths.py, so both guards below are no-ops there.
#
# This block used to put the repo's *parent* on sys.path, which only resolved
# through a `youtube_research -> YuBen` symlink that existed on one machine. On
# a clean checkout the script died with ModuleNotFoundError.
_REPO_ROOT = Path(__file__).resolve().parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
if "youtube_research" not in sys.modules:
    import types as _types

    _pkg = _types.ModuleType("youtube_research")
    _pkg.__path__ = [str(_REPO_ROOT)]  # type: ignore[attr-defined]
    sys.modules["youtube_research"] = _pkg

from googleapiclient.errors import HttpError
from youtube_research.youtube_api import (
    build_service,
    search_videos,
    get_video_details,
    has_english_audio,
    handle_http_error,
    http_error_note,
)

MAX_SHORT_SECONDS = 65  # tolerance above 60 for rounding / true Shorts


#: Progress goes through logging, not print: a handler never kills the run on a
#: console that can't encode the text (a Cyrillic keyword on a Windows console
#: with redirected output raised UnicodeEncodeError; reliability W4).
logger = logging.getLogger("yuben.research")


def log(msg: str) -> None:
    logger.info(msg)


def get_channel_stats(channel_ids: list) -> dict:
    """Return {channel_id: {subscriber_count, video_count, title, country}}.

    ``country`` is the channel's self-declared ISO 3166-1 alpha-2 code, already
    present in the ``snippet`` part this call requests — free to read, optional
    on YouTube's side, so downstream prefers rather than filters on it.
    """
    service = build_service()
    out: dict = {}
    ids = list({c for c in channel_ids if c})
    for i in range(0, len(ids), 50):
        batch = ids[i : i + 50]
        time.sleep(0.1)
        try:
            resp = (
                service.channels()
                .list(part="statistics,snippet", id=",".join(batch))
                .execute()
            )
        except HttpError as e:
            # Setup errors stop the run; quota keeps what was fetched.
            handle_http_error(e, "channel stats")
            log(f"channel stats error: {http_error_note(e)}")
            continue
        for item in resp.get("items", []):
            stats = item.get("statistics", {})
            out[item["id"]] = {
                "subscriber_count": int(stats.get("subscriberCount", 0)),
                "hidden_subs": stats.get("hiddenSubscriberCount", False),
                "channel_total_videos": int(stats.get("videoCount", 0)),
                "title": item.get("snippet", {}).get("title", ""),
                "country": (item.get("snippet", {}).get("country", "") or "").upper(),
            }
    return out


def run(
    keywords: list,
    days: int,
    published_after_floor: str,
    region_code: str = "",
    relevance_language: str = "",
) -> dict:
    floor_dt = datetime.fromisoformat(published_after_floor.replace("Z", "+00:00"))
    window_dt = datetime.now(timezone.utc) - timedelta(days=days)
    published_after = max(floor_dt, window_dt).strftime("%Y-%m-%dT%H:%M:%SZ")
    log(f"publishedAfter = {published_after}")
    if region_code or relevance_language:
        log(f"region hint: regionCode={region_code or '-'} lang={relevance_language or '-'}")

    seen: set = set()
    search_rows: list = []
    for idx, kw in enumerate(keywords, 1):
        log(f"[{idx}/{len(keywords)}] search: {kw}")
        for r in search_videos(
            kw,
            published_after,
            max_results=50,
            region_code=region_code,
            relevance_language=relevance_language,
        ):
            if r["video_id"] not in seen:
                seen.add(r["video_id"])
                search_rows.append(r)
    log(f"unique videos from search: {len(search_rows)}")

    ids = [r["video_id"] for r in search_rows]
    details = get_video_details(ids) if ids else []
    log(f"fetched details: {len(details)}")

    # KEEP only Shorts
    shorts = [v for v in details if 0 < v.get("duration_seconds", 0) <= MAX_SHORT_SECONDS]
    log(f"shorts (<= {MAX_SHORT_SECONDS}s): {len(shorts)}")

    duration_matches = len(shorts)
    shorts = [video for video in shorts if has_english_audio(video)]

    # Channel stats for virality signal
    chan_stats = get_channel_stats([v["channel_id"] for v in shorts])

    rows = []
    for v in shorts:
        cs = chan_stats.get(v["channel_id"], {})
        subs = cs.get("subscriber_count", 0)
        views = v["view_count"]
        vsr = round(views / subs, 2) if subs > 0 else None
        rows.append({
            "video_id": v["video_id"],
            "title": v["title"],
            "channel_id": v["channel_id"],
            "channel_name": v.get("channel_title", ""),
            "channel_country": cs.get("country", ""),
            "subscriber_count": subs,
            "subs_hidden": cs.get("hidden_subs", False),
            "view_count": views,
            "like_count": v["like_count"],
            "comment_count": v["comment_count"],
            "views_to_subs": vsr,
            "published_at": v.get("published_at", ""),
            "duration_seconds": v.get("duration_seconds", 0),
            "description": (v.get("description", "") or "")[:300],
            "url": f"https://www.youtube.com/shorts/{v['video_id']}",
            "watch_url": f"https://www.youtube.com/watch?v={v['video_id']}",
        })

    rows.sort(key=lambda x: x["view_count"], reverse=True)
    return {
        "published_after": published_after,
        "keywords": keywords,
        "total_search_unique": len(search_rows),
        "total_details": len(details),
        "total_shorts": duration_matches,
        "audio_language_excluded": duration_matches - len(shorts),
        "videos": rows,
    }


if __name__ == "__main__":
    import argparse

    logging.basicConfig(level=logging.INFO, format="%(message)s")

    p = argparse.ArgumentParser()
    p.add_argument("--keywords", nargs="+", required=True)
    p.add_argument("--days", type=int, default=180)
    p.add_argument("--floor", default="2025-12-01T00:00:00Z")
    a = p.parse_args()
    print(json.dumps(run(a.keywords, a.days, a.floor), indent=2, default=str))

"""Command-line entry point:  python -m watchlens <takeout.zip> [options]"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import webbrowser
from datetime import date, datetime, timedelta, timezone, tzinfo

from . import CREDIT, __version__
from .analyze import analyze
from .loader import load
from .report import render


class SystemLocal(tzinfo):
    """Your computer's time zone, with correct daylight-saving for every past date."""

    def utcoffset(self, dt):
        ts = time.mktime(dt.replace(tzinfo=None).timetuple())
        return timedelta(seconds=time.localtime(ts).tm_gmtoff)

    def dst(self, dt):
        return timedelta(0)

    def fromutc(self, dt):
        ts = dt.replace(tzinfo=timezone.utc).timestamp()
        off = timedelta(seconds=time.localtime(ts).tm_gmtoff)
        return (dt + off).replace(tzinfo=self)

    def tzname(self, dt):
        return time.strftime("%Z")

    def __str__(self):
        return f"your computer's time zone ({time.strftime('%Z')})"


def _tz(name):
    if not name:
        return SystemLocal()
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(name)
    except Exception:  # noqa: BLE001
        sys.exit(f"Unknown time zone '{name}'. Use a name like Asia/Kolkata or Europe/London.\n"
                 "On Windows you may first need:  pip install tzdata")


def find_takeout(start: str):
    """Look for takeout-*/ folders or takeout-*.zip in `start` and its parent."""
    for folder in (start, os.path.dirname(os.path.abspath(start))):
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        dirs = [os.path.join(folder, n) for n in names
                if (n.lower().startswith("takeout") and os.path.isdir(os.path.join(folder, n)))]
        zips = [os.path.join(folder, n) for n in names
                if n.lower().startswith("takeout") and n.lower().endswith((".zip",))
                and not os.path.isdir(os.path.join(folder, os.path.splitext(n)[0]))]
        if dirs or zips:
            return dirs + zips
    return []


def _date(s):
    try:
        return date.fromisoformat(s)
    except ValueError:
        raise argparse.ArgumentTypeError("use the format YYYY-MM-DD") from None


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        prog="watchlens",
        description="Turn your YouTube Google Takeout export into a private report. "
                    "Runs fully offline unless you pass --api-key.",
        epilog=f"{CREDIT}. Not affiliated with YouTube, Google or Anthropic.")
    p.add_argument("inputs", nargs="*", metavar="TAKEOUT",
                   help="Takeout .zip file(s), the unzipped Takeout folder, or watch-history.json. "
                        "If left out, WatchLens looks for a takeout-* folder or zip in the current "
                        "folder and the folder above it.")
    p.add_argument("-o", "--output",
                   help="report file to write (default: watchlens-report.html next to your Takeout export)")
    p.add_argument("--tz", help="time zone for hours/days, e.g. Asia/Kolkata (default: your computer's)")
    p.add_argument("--since", type=_date, help="only include history from this date (YYYY-MM-DD)")
    p.add_argument("--until", type=_date, help="only include history up to this date (YYYY-MM-DD)")
    p.add_argument("--year", type=int, help="shortcut for --since YEAR-01-01 --until YEAR-12-31")
    p.add_argument("--top", type=int, default=25, help="how many channels to list (default: %(default)s)")
    p.add_argument("--title", default="My YouTube, by the numbers", help="report title")
    p.add_argument("--json", metavar="FILE", help="also save all statistics as JSON")
    p.add_argument("--api-key", default=os.environ.get("YOUTUBE_API_KEY"),
                   help="optional YouTube Data API key for video lengths and categories "
                        "(or set YOUTUBE_API_KEY)")
    p.add_argument("--region", default="US", help="region for category names with --api-key (default: %(default)s)")
    p.add_argument("--cache", help="where to cache API lookups (default: watchlens-cache.json next to your export)")
    p.add_argument("--no-daily", action="store_true",
                   help="leave out the day-by-day calendar (smaller report, nicer for sharing)")
    p.add_argument("--no-open", action="store_true", help="don't open the report in your browser")
    p.add_argument("--version", action="version", version=f"WatchLens {__version__} - {CREDIT}")
    a = p.parse_args(argv)

    if a.year:
        a.since, a.until = date(a.year, 1, 1), date(a.year, 12, 31)
        if a.title == p.get_default("title"):
            a.title = f"My YouTube {a.year}, by the numbers"

    tz = _tz(a.tz)
    log = lambda *m: print(*m, file=sys.stderr)  # noqa: E731
    log(f"WatchLens {__version__} · {CREDIT} · runs offline on your computer")
    if not a.inputs:
        a.inputs = find_takeout(os.getcwd())
        if not a.inputs:
            log("No Takeout export given and none found next to WatchLens.\n"
                "Either put your takeout-... folder or .zip next to the watchlens folder, or run:\n"
                "  python -m watchlens path\\to\\takeout-xxxx.zip")
            return 2
        for x in a.inputs:
            log(f"  found {x}")

    # Keep personal output files next to the export, never inside the WatchLens project folder.
    out_dir = os.path.dirname(os.path.abspath(a.inputs[0]))
    a.output = a.output or os.path.join(out_dir, "watchlens-report.html")
    a.cache = a.cache or os.path.join(out_dir, "watchlens-cache.json")

    try:
        bundle = load(a.inputs, html_tz=tz)
    except (FileNotFoundError, OSError) as e:
        log(f"Error: {e}")
        return 2
    for src in bundle.sources:
        log(f"  read {src}")
    for w in bundle.warnings:
        log(f"  warning: {w}")
    log(f"  {len(bundle.watches):,} watch entries, {len(bundle.searches):,} searches, "
        f"{len(bundle.subscriptions):,} subscriptions")
    if not bundle.watches and not bundle.searches:
        log("\nNo YouTube watch or search history found. Check that you exported "
            "'YouTube and YouTube Music' with 'history' ticked (see README).")

    durations, categories, titles = {}, {}, {}
    if a.api_key:
        from .enrich import enrich
        ids = {w.video_id for w in bundle.watches if w.video_id and not w.is_ad}
        ids |= {m.video_id for m in bundle.messages if m.video_id}
        ids |= {i.video_id for items in bundle.playlists.values() for i in items}
        try:
            durations, categories, titles = enrich(ids, a.api_key, a.cache, a.region)
            log(f"  got lengths for {len(durations):,} videos")
        except Exception as e:  # noqa: BLE001
            log(f"  warning: YouTube API lookup failed, continuing without it: {e}")

    stats = analyze(bundle, tz, durations, categories, top_n=a.top, since=a.since, until=a.until,
                    extra_titles=titles, include_daily=not a.no_daily)
    html = render(stats, a.title)
    with open(a.output, "w", encoding="utf-8") as fh:
        fh.write(html)
    log(f"\nReport saved to {os.path.abspath(a.output)}")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(stats, fh, ensure_ascii=False, indent=2, default=str)
        log(f"Statistics saved to {os.path.abspath(a.json)}")
    if not a.no_open:
        try:
            webbrowser.open("file://" + os.path.abspath(a.output))
        except Exception:  # noqa: BLE001
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())

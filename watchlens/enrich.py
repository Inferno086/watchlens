"""Optional: look up video length and category with YouTube's official Data API.

Only used when you pass --api-key. What is sent to Google: the public video IDs
from your history (Google already has your history, so nothing new is revealed).
Results are cached in a local file so re-runs don't query again.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Dict, Iterable, Tuple

API = "https://www.googleapis.com/youtube/v3/"
_DUR = re.compile(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?")


def parse_duration(iso: str) -> int:
    m = _DUR.fullmatch(iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def _get(endpoint: str, params: dict) -> dict:
    url = API + endpoint + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "WatchLens"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            msg = json.loads(body)["error"]["message"]
        except Exception:  # noqa: BLE001
            msg = body[:200]
        raise RuntimeError(f"YouTube API error ({e.code}): {msg}") from None


def enrich(video_ids: Iterable[str], api_key: str, cache_path: str,
           region: str = "US") -> Tuple[Dict[str, int], Dict[str, str], Dict[str, tuple]]:
    """Return ({video_id: seconds}, {video_id: category name}, {video_id: (title, channel)})."""
    cache = {"videos": {}, "categories": {}}
    if os.path.exists(cache_path):
        try:
            with open(cache_path, encoding="utf-8") as fh:
                cache = json.load(fh)
        except (OSError, json.JSONDecodeError):
            pass
    vids = cache.setdefault("videos", {})
    cats = cache.setdefault("categories", {})

    todo = sorted({v for v in video_ids if v and (v not in vids or (vids[v] and "t" not in vids[v]))})
    if todo:
        print(f"  Looking up {len(todo):,} videos with the YouTube API "
              f"(~{len(todo) // 50 + 1:,} requests)...", file=sys.stderr)
    for i in range(0, len(todo), 50):
        batch = todo[i:i + 50]
        data = _get("videos", {"part": "contentDetails,snippet", "id": ",".join(batch),
                               "key": api_key, "maxResults": 50})
        found = set()
        for item in data.get("items", []):
            found.add(item["id"])
            sn = item["snippet"]
            vids[item["id"]] = {"s": parse_duration(item["contentDetails"].get("duration", "")),
                                "c": sn.get("categoryId"), "t": sn.get("title"), "ch": sn.get("channelTitle")}
        for v in batch:
            if v not in found:
                vids[v] = None  # deleted/private: remember so we don't ask again
        if (i // 50) % 20 == 19:
            print(f"    {min(i + 50, len(todo)):,}/{len(todo):,}", file=sys.stderr)
            _save(cache_path, cache)

    if not cats.get(region):
        data = _get("videoCategories", {"part": "snippet", "regionCode": region, "key": api_key})
        cats[region] = {it["id"]: it["snippet"]["title"] for it in data.get("items", [])}
    _save(cache_path, cache)

    names = cats.get(region, {})
    durations = {v: d["s"] for v, d in vids.items() if d and d.get("s")}
    categories = {v: names.get(d["c"], "Other") for v, d in vids.items() if d and d.get("c")}
    titles = {v: (d["t"], d.get("ch")) for v, d in vids.items() if d and d.get("t")}
    return durations, categories, titles


def _save(path: str, cache: dict) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(cache, fh)
    os.replace(tmp, path)

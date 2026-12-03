"""Turn parsed records into statistics (a plain, JSON-serialisable dict)."""

from __future__ import annotations

import re
import statistics
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, tzinfo
from typing import Dict, List, Optional

from .models import Bundle, Watch

SESSION_GAP = timedelta(minutes=30)   # a pause longer than this starts a new session
NIGHT_HOURS = range(0, 5)             # 00:00-04:59 counts as "late night"
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# Small multilingual-ish stopword list for the "words you search for" chart.
STOPWORDS = set("""
a an the and or of to in on for with without by at from is are was were be how what why when who
which where do does did vs v i me my you your it its this that these those into about as can
full new video videos official 2018 2019 2020 2021 2022 2023 2024 2025 2026 2027 ka ki ke hai
se ko aur mein me kya kaise
""".split())


def _iso(d) -> Optional[str]:
    return d.isoformat() if d else None


def estimate_seconds(watches: List[Watch], durations: Dict[str, int]) -> List[float]:
    """Rough time spent on each watch.

    Takeout only records *when* you opened a video, not how long you stayed.
    We use the time until you opened the next video (capped by the video's real
    length when known). The last video before a long pause gets its real length
    if known, otherwise your typical per-video time.
    """
    n = len(watches)
    est: List[Optional[float]] = [None] * n
    for i, w in enumerate(watches):
        dur = durations.get(w.video_id) if w.video_id else None
        gap = (watches[i + 1].time - w.time) if i + 1 < n else None
        if gap is not None and gap <= SESSION_GAP:
            g = gap.total_seconds()
            est[i] = min(g, dur) if dur else g
        elif dur:
            est[i] = float(dur)
    known = [e for e in est if e]
    typical = statistics.median(known) if known else 300.0
    return [e if e is not None else typical for e in est]


def _streak(days: List[date]):
    best = (0, None, None)
    if not days:
        return best
    run_start = prev = days[0]
    length = 1
    for d in days[1:]:
        if d - prev == timedelta(days=1):
            length += 1
        else:
            if length > best[0]:
                best = (length, run_start, prev)
            run_start, length = d, 1
        prev = d
    if length > best[0]:
        best = (length, run_start, prev)
    return best


def analyze(bundle: Bundle, tz: tzinfo, durations: Optional[Dict[str, int]] = None,
            categories: Optional[Dict[str, str]] = None, top_n: int = 25,
            since: Optional[date] = None, until: Optional[date] = None,
            extra_titles: Optional[Dict[str, tuple]] = None, include_daily: bool = True) -> dict:
    durations = durations or {}
    categories = categories or {}

    def local(dt: datetime) -> datetime:
        return dt.astimezone(tz)

    def in_range(dt: datetime) -> bool:
        d = local(dt).date()
        return (since is None or d >= since) and (until is None or d <= until)

    all_w = [w for w in bundle.watches if in_range(w.time)]
    ads = [w for w in all_w if w.is_ad]
    real = [w for w in all_w if not w.is_ad]
    est = estimate_seconds(real, durations)
    est_by_obj = {id(w): s for w, s in zip(real, est)}

    videos = [w for w in real if not w.is_music]
    music = [w for w in real if w.is_music]
    removed = [w for w in videos if w.removed]
    known = [w for w in videos if not w.removed]
    searches = [s for s in bundle.searches if in_range(s.time)]

    out: dict = {"generated_at": datetime.now(tz).isoformat(timespec="seconds"),
                 "timezone": str(tz), "has_durations": bool(durations),
                 "has_categories": bool(categories)}

    if not real and not searches:
        out["empty"] = True
        return out

    # ------------------------------------------------------------------ overview
    times = [local(w.time) for w in real] or [local(s.time) for s in searches]
    first, last = min(times), max(times)
    active_days = sorted({local(w.time).date() for w in videos})
    span_days = (last.date() - first.date()).days + 1
    hours = lambda ws: sum(est_by_obj[id(w)] for w in ws) / 3600  # noqa: E731

    out["overview"] = {
        "first": _iso(first), "last": _iso(last), "span_days": span_days,
        "videos": len(videos), "unique_videos": len({w.video_id for w in videos if w.video_id}),
        "unique_channels": len({w.channel for w in known}),
        "music_plays": len(music), "ads": len(ads), "removed": len(removed),
        "active_days": len(active_days),
        "per_active_day": round(len(videos) / len(active_days), 1) if active_days else 0,
        "per_day": round(len(videos) / span_days, 1) if span_days else 0,
        "est_hours_videos": round(hours(videos), 1),
        "est_hours_music": round(hours(music), 1),
        "searches": len(searches), "subscriptions": len(bundle.subscriptions),
    }

    # ------------------------------------------------------------------ channels
    ch_count: Counter = Counter()
    ch_secs: Dict[str, float] = defaultdict(float)
    ch_first: Dict[str, datetime] = {}
    ch_last: Dict[str, datetime] = {}
    ch_id: Dict[str, Optional[str]] = {}
    for w in known:
        c = w.channel
        ch_count[c] += 1
        ch_secs[c] += est_by_obj[id(w)]
        t = local(w.time)
        ch_first[c] = min(ch_first.get(c, t), t)
        ch_last[c] = max(ch_last.get(c, t), t)
        ch_id.setdefault(c, w.channel_id)

    def ch_row(c):
        return {"channel": c, "channel_id": ch_id.get(c), "videos": ch_count[c],
                "hours": round(ch_secs[c] / 3600, 1),
                "share": round(100 * ch_count[c] / len(known), 1) if known else 0,
                "first": _iso(ch_first[c].date()), "last": _iso(ch_last[c].date())}

    out["top_channels"] = [ch_row(c) for c, _ in ch_count.most_common(top_n)]
    out["top_channels_by_time"] = [ch_row(c) for c, _ in
                                   sorted(ch_secs.items(), key=lambda kv: -kv[1])[:top_n]]
    once = sum(1 for c in ch_count.values() if c == 1)
    out["channels_once"] = {"count": once,
                            "share": round(100 * once / len(ch_count), 1) if ch_count else 0}

    # ------------------------------------------------------------------ habits
    by_hour = [0] * 24
    by_wd = [0] * 7
    heat = [[0] * 24 for _ in range(7)]
    by_month: Counter = Counter()
    for w in videos:
        t = local(w.time)
        by_hour[t.hour] += 1
        by_wd[t.weekday()] += 1
        heat[t.weekday()][t.hour] += 1
        by_month[t.strftime("%Y-%m")] += 1
    out["by_hour"], out["by_weekday"], out["heatmap"] = by_hour, by_wd, heat

    # fill empty months so the timeline has no holes
    months = []
    if videos:
        y, m = first.year, first.month
        while (y, m) <= (last.year, last.month):
            key = f"{y:04d}-{m:02d}"
            months.append([key, by_month.get(key, 0)])
            m += 1
            if m == 13:
                y, m = y + 1, 1
    out["by_month"] = months

    # per year
    years = defaultdict(list)
    for w in videos:
        years[local(w.time).year].append(w)
    yrows = []
    for y in sorted(years):
        ws = years[y]
        cc = Counter(w.channel for w in ws if not w.removed)
        top = cc.most_common(1)[0] if cc else (None, 0)
        yrows.append({"year": y, "videos": len(ws), "hours": round(hours(ws), 1),
                      "channels": len(cc), "top_channel": top[0], "top_channel_videos": top[1]})
    out["by_year"] = yrows

    # ------------------------------------------------------------------ highlights
    hl = {}
    if videos:
        fw = videos[0]
        hl["first_video"] = {"title": fw.title, "channel": fw.channel, "video_id": fw.video_id,
                             "date": _iso(local(fw.time).date())}
        day_counts = Counter(local(w.time).date() for w in videos)
        bd, bc = max(day_counts.items(), key=lambda kv: (kv[1], kv[0]))
        hl["busiest_day"] = {"date": _iso(bd), "videos": bc}
        s_len, s_start, s_end = _streak(active_days)
        hl["longest_streak"] = {"days": s_len, "start": _iso(s_start), "end": _iso(s_end)}

        # sessions (on videos + music, since they interleave)
        best = None
        start_i = 0
        for i in range(1, len(real) + 1):
            if i == len(real) or real[i].time - real[i - 1].time > SESSION_GAP:
                seg = real[start_i:i]
                secs = (seg[-1].time - seg[0].time).total_seconds() + est_by_obj[id(seg[-1])]
                if best is None or len(seg) > best[0]:
                    best = (len(seg), seg[0].time, secs)
                start_i = i
        if best:
            hl["biggest_binge"] = {"videos": best[0], "start": _iso(local(best[1])),
                                   "hours": round(best[2] / 3600, 1)}

        night = sum(by_hour[h] for h in NIGHT_HOURS)
        hl["night_owl_share"] = round(100 * night / len(videos), 1)
        hl["favourite_hour"] = max(range(24), key=lambda h: by_hour[h])
        hl["favourite_weekday"] = WEEKDAYS[max(range(7), key=lambda d: by_wd[d])]
        weekend = by_wd[5] + by_wd[6]
        hl["weekend_share"] = round(100 * weekend / len(videos), 1)

        if ch_count:
            loyal = [c for c, n in ch_count.items() if n >= 5]
            if loyal:
                c = max(loyal, key=lambda c: (ch_last[c] - ch_first[c], ch_count[c]))
                hl["longest_loyalty"] = {"channel": c, "since": _iso(ch_first[c].date()),
                                         "years": round((ch_last[c] - ch_first[c]).days / 365.25, 1),
                                         "videos": ch_count[c]}
            # newest obsession: most-watched channel first seen in the last 365 days of data
            cutoff = last - timedelta(days=365)
            fresh = [c for c in ch_count if ch_first[c] >= cutoff and ch_count[c] >= 3]
            if fresh and span_days > 400:
                c = max(fresh, key=lambda c: ch_count[c])
                hl["new_favourite"] = {"channel": c, "since": _iso(ch_first[c].date()),
                                       "videos": ch_count[c]}
    out["highlights"] = hl

    # ------------------------------------------------------------------ on repeat
    def musicish(w: Watch) -> bool:
        ch = w.channel or ""
        return (w.is_music or ch.endswith(" - Topic") or "VEVO" in ch
                or categories.get(w.video_id) == "Music")

    def repeat_list(ws, n=25):
        cnt: Counter = Counter()
        first_t: Dict[str, datetime] = {}
        last_t: Dict[str, datetime] = {}
        secs: Dict[str, float] = defaultdict(float)
        meta = {}
        for w in ws:
            v = w.video_id
            cnt[v] += 1
            first_t[v] = min(first_t.get(v, w.time), w.time)
            last_t[v] = max(last_t.get(v, w.time), w.time)
            secs[v] += est_by_obj[id(w)]
            meta[v] = (w.title, w.channel)
        return [{"video_id": v, "title": meta[v][0], "channel": meta[v][1], "times": c,
                 "first": _iso(local(first_t[v]).date()), "last": _iso(local(last_t[v]).date()),
                 "hours": round(secs[v] / 3600, 1)}
                for v, c in cnt.most_common(n) if c >= 2]

    playable = [w for w in real if w.video_id and not w.removed]
    out["on_repeat"] = {"videos": repeat_list([w for w in playable if not musicish(w)]),
                        "music": repeat_list([w for w in playable if musicish(w)])}
    out["rewatched"] = out["on_repeat"]["videos"]
    if out["rewatched"]:
        hl["most_rewatched"] = out["rewatched"][0]
    if out["on_repeat"]["music"]:
        hl["most_replayed_song"] = out["on_repeat"]["music"][0]

    # ------------------------------------------------------------------ searches
    if searches:
        qc = Counter(s.query.lower() for s in searches)
        wc: Counter = Counter()
        for s in searches:
            for word in re.findall(r"[^\W_]{2,}", s.query.lower()):
                if word not in STOPWORDS and not word.isdigit():
                    wc[word] += 1
        out["searches"] = {
            "total": len(searches), "unique": len(qc),
            "top_queries": [[q, n] for q, n in qc.most_common(20)],
            "top_words": [[w, n] for w, n in wc.most_common(30)],
            "first": {"query": searches[0].query, "date": _iso(local(searches[0].time).date())},
        }

    # ------------------------------------------------------------------ music
    if music:
        def artist(w):
            return re.sub(r"\s+-\s+Topic$", "", w.channel) if w.channel else None
        ac = Counter(artist(w) for w in music if w.channel)
        sc = Counter((w.title, artist(w)) for w in music if w.channel)
        out["music"] = {
            "plays": len(music), "hours": round(hours(music), 1),
            "artists": len(ac),
            "top_artists": [[a, n] for a, n in ac.most_common(15)],
            "top_songs": [{"title": t, "artist": a, "plays": n} for (t, a), n in sc.most_common(15)],
        }

    # ------------------------------------------------------------------ subscriptions
    if bundle.subscriptions:
        watched_ids = {w.channel_id for w in known if w.channel_id}
        watched_names = set(ch_count)
        sub_ids = {s.channel_id for s in bundle.subscriptions}
        never = [s.title for s in bundle.subscriptions
                 if s.channel_id not in watched_ids and s.title not in watched_names]
        not_subbed = [ch_row(c) for c, _ in ch_count.most_common(200)
                      if ch_id.get(c) and ch_id[c] not in sub_ids][:10]
        out["subscriptions"] = {"total": len(bundle.subscriptions),
                                "never_watched": sorted(never, key=str.lower),
                                "top_not_subscribed": not_subbed}

    # ------------------------------------------------------------------ comments & live chats
    titles = dict(extra_titles or {})
    for u in bundle.uploads:
        if u.video_id and u.title:
            titles.setdefault(u.video_id, (u.title, bundle.own_channel))
    for w in bundle.watches:
        if w.video_id and not w.removed and not w.is_ad:
            titles[w.video_id] = (w.title, w.channel)

    def vinfo(vid):
        t = titles.get(vid)
        return {"video_id": vid, "title": t[0] if t else None, "channel": t[1] if t else None}

    def msg_in_range(m):
        return m.time is None or in_range(m.time)

    for kind, key in (("comment", "comments"), ("chat", "chats")):
        ms = sorted((m for m in bundle.messages if m.kind == kind and msg_in_range(m)),
                    key=lambda m: m.time or datetime.min.replace(tzinfo=tz))
        if not ms:
            continue
        timed = [m for m in ms if m.time]
        by_year = Counter(local(m.time).year for m in timed)
        per_video = Counter(m.video_id for m in ms if m.video_id)
        block = {"total": len(ms), "videos": len(per_video),
                 "by_year": [[y, by_year[y]] for y in sorted(by_year)],
                 "top_videos": [dict(vinfo(v), count=n) for v, n in per_video.most_common(8) if n >= 2]}
        if timed:
            f = timed[0]
            block["first"] = dict(vinfo(f.video_id), date=_iso(local(f.time).date()), text=f.text[:280])
            words = [len(m.text.split()) for m in ms if m.text]
            block["avg_words"] = round(sum(words) / len(words), 1) if words else 0
        out[key] = block

    # ------------------------------------------------------------------ playlists & watch later
    if bundle.playlists:
        watched_at: Dict[str, List[datetime]] = defaultdict(list)
        for w in bundle.watches:
            if w.video_id and not w.is_ad:
                watched_at[w.video_id].append(w.time)
        pls = []
        for name, items in bundle.playlists.items():
            added = [i.added for i in items if i.added]
            pls.append({"name": name, "videos": len(items),
                        "first_added": _iso(local(min(added)).date()) if added else None,
                        "last_added": _iso(local(max(added)).date()) if added else None})
        pls.sort(key=lambda x: -x["videos"])
        block = {"playlists": pls}
        wl_name = next((n for n in bundle.playlists if n.lower().startswith("watch later")), None)
        if wl_name:
            items = bundle.playlists[wl_name]
            history_start = min((w.time for w in bundle.watches), default=None)
            judged = [i for i in items if i.added and history_start and i.added >= history_start]
            done = [i for i in judged if any(t >= i.added for t in watched_at.get(i.video_id, []))]
            waiting = sorted((i for i in items if i.added and i not in done), key=lambda i: i.added)
            last_t = max((w.time for w in bundle.watches), default=None)
            block["watch_later"] = {
                "saved": len(items), "judged": len(judged), "watched": len(done),
                "share": round(100 * len(done) / len(judged), 1) if judged else None,
                "oldest_waiting": (dict(vinfo(waiting[0].video_id), added=_iso(local(waiting[0].added).date()),
                                        days=(last_t - waiting[0].added).days if last_t else None)
                                   if waiting else None)}
        out["playlists"] = block

    # ------------------------------------------------------------------ music library, uploads, misc
    if bundle.library:
        arts = Counter(x.artist for x in bundle.library if x.artist)
        out["library"] = {"songs": len(bundle.library), "artists": len(arts),
                          "top_artists": [[a, n] for a, n in arts.most_common(10)]}
    if bundle.uploads:
        ups = sorted(bundle.uploads, key=lambda u: u.created or datetime.max.replace(tzinfo=tz))
        out["uploads"] = {
            "channel": bundle.own_channel, "count": len(ups),
            "privacy": [[k, n] for k, n in Counter(u.privacy or "?" for u in ups).most_common()],
            "categories": [[k, n] for k, n in Counter(u.category or "?" for u in ups).most_common()],
            "first": dict(title=ups[0].title, date=_iso(local(ups[0].created).date()) if ups[0].created else None),
            "latest": dict(title=ups[-1].title, date=_iso(local(ups[-1].created).date()) if ups[-1].created else None),
        }
    out["extras"] = {"posts_viewed": bundle.posts_viewed,
                     "playables": [[g, n] for g, n in bundle.playables.most_common()],
                     "no_search_history": bool(bundle.watches) and not bundle.searches}

    # ------------------------------------------------------------------ day-by-day log
    if include_daily and real:
        ch_index: Dict[str, int] = {}
        days: Dict[str, list] = defaultdict(list)
        for w in real:
            t = local(w.time)
            ci = -1
            if w.channel:
                ci = ch_index.setdefault(w.channel, len(ch_index))
            kind = 2 if w.removed else (1 if musicish(w) else 0)
            days[t.strftime("%Y-%m-%d")].append(
                [t.hour * 60 + t.minute, w.title, ci, w.video_id or "", kind, round(est_by_obj[id(w)] / 60)])
        out["daily"] = {"channels": list(ch_index), "days": dict(sorted(days.items()))}

    # ------------------------------------------------------------------ enrichment
    if durations:
        with_dur = [w for w in known if w.video_id in durations]
        lens = [durations[w.video_id] for w in with_dur]
        if lens:
            buckets = [("Under 1 min", 0, 60), ("1-4 min", 60, 240), ("4-10 min", 240, 600),
                       ("10-20 min", 600, 1200), ("20-60 min", 1200, 3600), ("Over 1 hour", 3600, 10**9)]
            longest = max(with_dur, key=lambda w: durations[w.video_id])
            out["durations"] = {
                "coverage": round(100 * len(with_dur) / len(known), 1) if known else 0,
                "median_minutes": round(statistics.median(lens) / 60, 1),
                "listed_hours": round(sum(lens) / 3600, 1),
                "buckets": [[name, sum(1 for x in lens if lo <= x < hi)] for name, lo, hi in buckets],
                "longest": {"title": longest.title, "channel": longest.channel,
                            "minutes": round(durations[longest.video_id] / 60)},
            }
    if categories:
        cat_n: Counter = Counter()
        cat_s: Dict[str, float] = defaultdict(float)
        for w in known:
            cat = categories.get(w.video_id)
            if cat:
                cat_n[cat] += 1
                cat_s[cat] += est_by_obj[id(w)]
        out["categories"] = [{"category": c, "videos": n, "hours": round(cat_s[c] / 3600, 1)}
                             for c, n in cat_n.most_common()]
    return out

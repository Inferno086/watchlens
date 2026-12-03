"""Render the statistics dict as one self-contained, offline HTML page."""

from __future__ import annotations

import json
from datetime import date, datetime
from html import escape
from typing import Optional

from . import CREDIT, __version__
from .analyze import WEEKDAYS
from .charts import columns, heatmap, ranked

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _d(iso: Optional[str]) -> str:
    """'2024-03-05' or full ISO datetime -> '5 Mar 2024'."""
    if not iso:
        return "-"
    d = datetime.fromisoformat(iso) if "T" in iso else date.fromisoformat(iso)
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def _n(v) -> str:
    return f"{v:,.0f}" if float(v).is_integer() else f"{v:,.1f}"


def _hour(h: int) -> str:
    return f"{h:02d}:00-{(h + 1) % 24:02d}:00"


def _vlink(title: str, vid: Optional[str]) -> str:
    t = escape(title or "")
    if vid:
        return f'<a href="https://www.youtube.com/watch?v={escape(vid)}" rel="noreferrer" target="_blank">{t}</a>'
    return t


def _unknown(vid: Optional[str]) -> str:
    return f"youtube.com/watch?v={vid}" if vid else "a video"


def _clink(name: str, cid: Optional[str]) -> str:
    n = escape(name or "")
    if cid:
        return f'<a href="https://www.youtube.com/channel/{escape(cid)}" rel="noreferrer" target="_blank">{n}</a>'
    return n


def _card(label: str, value: str, sub: str = "") -> str:
    return (f'<div class="card"><div class="c-label">{escape(label)}</div>'
            f'<div class="c-value">{value}</div>'
            + (f'<div class="c-sub">{sub}</div>' if sub else "") + "</div>")


def _section(sid: str, title: str, body: str, intro: str = "") -> str:
    return (f'<section id="{sid}"><h2>{escape(title)}</h2>'
            + (f'<p class="intro">{intro}</p>' if intro else "") + body + "</section>")


def render(s: dict, title: str = "My YouTube, by the numbers") -> str:
    if s.get("empty"):
        body = ('<section><h2>No watch history found</h2><p>WatchLens could not find any YouTube watch '
                'or search history in the files you gave it. See the README for how to export the right '
                'data from Google Takeout.</p></section>')
        return _page(title, "", body, s)

    o = s["overview"]
    hl = s.get("highlights", {})
    secs = []

    # ------------------------------------------------------------------ hero numbers
    hours = o["est_hours_videos"]
    cards = [
        _card("Videos watched", _n(o["videos"]), f'{_n(o["unique_videos"])} different videos'),
        _card("Time watching", f"≈ {_n(round(hours))} h", f"about {_n(round(hours / 24, 1))} full days · estimate"),
        _card("Channels", _n(o["unique_channels"]),
              f'{s["channels_once"]["share"]}% watched only once' if "channels_once" in s else ""),
        _card("Days with YouTube", _n(o["active_days"]),
              f'out of {_n(o["span_days"])} days · {o["per_active_day"]} videos on those days'),
    ]
    if o["searches"]:
        cards.append(_card("Searches", _n(o["searches"]), ""))
    talk_n = s.get("comments", {}).get("total", 0) + s.get("chats", {}).get("total", 0)
    if talk_n:
        cards.append(_card("Comments & chats", _n(talk_n), "written by you, all time"))
    if o["music_plays"]:
        cards.append(_card("YouTube Music plays", _n(o["music_plays"]), f'≈ {_n(round(o["est_hours_music"]))} h'))
    hero = (f'<div class="range">{_d(o["first"])} → {_d(o["last"])}</div>'
            f'<div class="cards">{"".join(cards)}</div>')

    # ------------------------------------------------------------------ highlights
    hc = []
    if "first_video" in hl:
        f = hl["first_video"]
        hc.append(_card("Your first video on record", _vlink(f["title"], f["video_id"]),
                        f'{escape(f["channel"] or "")} · {_d(f["date"])}'))
    if s.get("top_channels"):
        t = s["top_channels"][0]
        hc.append(_card("Your #1 channel", escape(t["channel"]),
                        f'{_n(t["videos"])} videos · {t["share"]}% of everything you watched'))
    if "busiest_day" in hl:
        hc.append(_card("Busiest day ever", _d(hl["busiest_day"]["date"]),
                        f'{hl["busiest_day"]["videos"]} videos in one day'))
    if "biggest_binge" in hl:
        b = hl["biggest_binge"]
        hc.append(_card("Biggest binge", f'{b["videos"]} videos',
                        f'non-stop on {_d(b["start"])} · ≈ {b["hours"]} h'))
    if "longest_streak" in hl and hl["longest_streak"]["days"]:
        st = hl["longest_streak"]
        hc.append(_card("Longest daily streak", f'{st["days"]} days', f'{_d(st["start"])} → {_d(st["end"])}'))
    if "favourite_hour" in hl:
        hc.append(_card("Favourite time", _hour(hl["favourite_hour"]),
                        f'Favourite day: {hl["favourite_weekday"]}'))
    if "night_owl_share" in hl:
        hc.append(_card("Night owl score", f'{hl["night_owl_share"]}%', "of videos watched between midnight and 5 am"))
    if "most_rewatched" in hl:
        r = hl["most_rewatched"]
        hc.append(_card("Most rewatched", _vlink(r["title"], r["video_id"]),
                        f'{r["times"]} times · {escape(r["channel"] or "")}'))
    if "most_replayed_song" in hl:
        r = hl["most_replayed_song"]
        hc.append(_card("Most replayed song", _vlink(r["title"], r["video_id"]),
                        f'{r["times"]} plays · {escape(r["channel"] or "")}'))
    if "longest_loyalty" in hl:
        lo = hl["longest_loyalty"]
        hc.append(_card("Longest-running favourite", escape(lo["channel"]),
                        f'watching since {_d(lo["since"])} ({lo["years"]} years, {lo["videos"]} videos)'))
    if "new_favourite" in hl:
        nf = hl["new_favourite"]
        hc.append(_card("Newest obsession", escape(nf["channel"]),
                        f'discovered {_d(nf["since"])} · {nf["videos"]} videos since'))
    if hc:
        secs.append(_section("highlights", "Highlights", f'<div class="cards hl">{"".join(hc)}</div>'))

    # ------------------------------------------------------------------ channels
    if s.get("top_channels"):
        rows = [(_clink(c["channel"], c["channel_id"]), c["videos"],
                 f'{c["share"]}% · ≈ {_n(c["hours"])} h · {_d(c["first"])} → {_d(c["last"])}')
                for c in s["top_channels"]]
        by_count = ranked(rows, unit=" videos", limit=10)
        rows_t = [(_clink(c["channel"], c["channel_id"]), c["hours"], f'{_n(c["videos"])} videos')
                  for c in s["top_channels_by_time"]]
        by_time = ranked(rows_t, unit=" h", limit=10)
        secs.append(_section(
            "channels", "Top channels",
            f'<div class="two"><div><h3>By number of videos</h3>{by_count}</div>'
            f'<div><h3>By estimated time</h3>{by_time}</div></div>'))

    # ------------------------------------------------------------------ habits
    hrs = [f"{h:02d}" for h in range(24)]
    habit = (
        '<div class="two"><div><h3>Time of day</h3>'
        + columns(hrs, s["by_hour"], show_label=[h % 3 == 0 for h in range(24)],
                  tips=[f"{_hour(h)}: {v:,} videos" for h, v in enumerate(s["by_hour"])], aria="Videos by hour")
        + '</div><div><h3>Day of week</h3>'
        + columns(WEEKDAYS, s["by_weekday"], aria="Videos by weekday")
        + f'<p class="muted small">{hl.get("weekend_share", 0)}% of your videos are watched on weekends.</p>'
        + '</div></div><h3>Week at a glance</h3>'
        + '<div class="scroll">' + heatmap(s["heatmap"], WEEKDAYS, aria="Weekday by hour heatmap") + '</div>'
    )
    secs.append(_section("habits", "When you watch", habit,
                         f'Times are shown in <b>{escape(s["timezone"])}</b>. Hover or tap a bar for exact numbers.'))

    # ------------------------------------------------------------------ over time
    if s.get("by_month"):
        bm = s["by_month"]
        labels, show = [], []
        for i, (k, _v) in enumerate(bm):
            y, m = k.split("-")
            labels.append(y if (m == "01" or i == 0) and len(bm) > 14 else MONTHS[int(m) - 1])
            show.append(len(bm) <= 14 or m == "01" or i == 0)
        tips = [f"{MONTHS[int(k[5:]) - 1]} {k[:4]}: {v:,} videos" for k, v in bm]
        chart = columns(labels, [v for _, v in bm], tips=tips, show_label=show, width=1000, height=230,
                        label_anchor="start" if len(bm) > 14 else "middle", aria="Videos per month")
        yr = "".join(
            f'<tr><td>{y["year"]}</td><td class="num">{_n(y["videos"])}</td><td class="num hide-sm">≈ {_n(y["hours"])}</td>'
            f'<td class="num">{_n(y["channels"])}</td><td>{escape(y["top_channel"] or "-")} '
            f'<span class="muted">({y["top_channel_videos"]})</span></td></tr>' for y in s["by_year"])
        table = ('<div class="tbl"><table><thead><tr><th>Year</th><th class="num">Videos</th><th class="num hide-sm">Hours</th>'
                 f'<th class="num">Channels</th><th>#1 channel</th></tr></thead><tbody>{yr}</tbody></table></div>')
        secs.append(_section("timeline", "Over the years", f'<h3>Videos per month</h3><div class="scroll">{chart}</div>'
                            f"<h3>Year by year</h3>{table}"))

    # ------------------------------------------------------------------ on repeat
    rep = s.get("on_repeat") or {"videos": s.get("rewatched", []), "music": []}
    if rep["videos"] or rep["music"]:
        def rep_rows(items):
            return [(_vlink(r["title"], r["video_id"]), r["times"],
                     f'{r["channel"] or ""} · {_d(r["first"])} → {_d(r["last"])} · ≈ {_n(r["hours"])} h')
                    for r in items]
        cols = []
        if rep["videos"]:
            cols.append(f'<div><h3>Videos</h3>{ranked(rep_rows(rep["videos"]), unit="×", limit=10)}</div>')
        if rep["music"]:
            cols.append(f'<div><h3>Music</h3>{ranked(rep_rows(rep["music"]), unit="×", limit=10)}</div>')
        secs.append(_section("rewatched", "On repeat", f'<div class="two">{"".join(cols)}</div>',
                             "What you played two or more times. Music means YouTube Music plays, artist "
                             "“- Topic” and VEVO channels"
                             + (", and videos in the Music category." if s.get("has_categories") else ".")))

    # ------------------------------------------------------------------ day by day
    if s.get("daily"):
        data = json.dumps(s["daily"], ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
        secs.append(_section(
            "days", "Day by day",
            '<div class="day-controls">'
            '<button type="button" id="d-prev" title="Previous day with videos">◀</button>'
            '<input type="date" id="d-pick" aria-label="Pick a date">'
            '<button type="button" id="d-next" title="Next day with videos">▶</button>'
            '<button type="button" id="d-busiest">Busiest day</button>'
            '<button type="button" id="d-random">Random day</button></div>'
            '<div id="d-years" class="chips"></div>'
            '<div class="scroll"><svg id="d-cal" class="chart cal" role="img" aria-label="Calendar"></svg></div>'
            '<div id="d-panel" aria-live="polite"></div>'
            f'<script type="application/json" id="d-data">{data}</script>',
            "Pick a date, or tap a square in the calendar, to see everything you watched that day."))

    # ------------------------------------------------------------------ categories / durations
    if s.get("categories"):
        rows = [(escape(c["category"]), c["videos"], f'≈ {_n(c["hours"])} h') for c in s["categories"]]
        secs.append(_section("categories", "What kind of videos", ranked(rows, unit=" videos", limit=10)))
    if s.get("durations"):
        du = s["durations"]
        b = du["buckets"]
        body = ('<div class="scroll">' + columns([x[0] for x in b], [x[1] for x in b], width=1000, height=210,
                                                 aria="Video length") + "</div>"
                + f'<p class="muted small">Median video length: {du["median_minutes"]} min. Longest video you opened: '
                  f'{escape(du["longest"]["title"])} ({du["longest"]["minutes"]} min). Lengths known for '
                  f'{du["coverage"]}% of videos.</p>')
        secs.append(_section("lengths", "How long are the videos you watch", body))
    if not s.get("has_durations"):
        secs.append(_section("more", "Want categories and exact video lengths?",
                             '<p>Google’s export doesn’t include how long each video is or what category it '
                             'belongs to. Run WatchLens again with a free YouTube API key '
                             '(<code>--api-key</code>, see the README) to add a category breakdown, video-length '
                             'chart and more accurate watch-time numbers.</p>'))

    # ------------------------------------------------------------------ searches
    if s.get("searches"):
        se = s["searches"]
        q = ranked([(escape(x), n, "") for x, n in se["top_queries"]], limit=10)
        words = "".join(f'<span class="chip" style="font-size:{0.8 + 0.9 * n / se["top_words"][0][1]:.2f}rem">'
                        f'{escape(w)} <small>{n}</small></span>' for w, n in se["top_words"])
        secs.append(_section(
            "searches", "What you search for",
            f'<div class="two"><div><h3>Top searches</h3>{q}</div><div><h3>Top words</h3>'
            f'<div class="chips">{words}</div><p class="muted small">{_n(se["total"])} searches, '
            f'{_n(se["unique"])} different. First on record: “{escape(se["first"]["query"])}” '
            f'on {_d(se["first"]["date"])}.</p></div></div>'))

    # ------------------------------------------------------------------ music
    if s.get("music"):
        mu = s["music"]
        a = ranked([(escape(x), n, "") for x, n in mu["top_artists"]], unit=" plays", limit=10)
        t = ranked([(escape(x["title"]), x["plays"], x["artist"] or "") for x in mu["top_songs"]],
                   unit=" plays", limit=10)
        secs.append(_section("music", "YouTube Music",
                             f'<div class="two"><div><h3>Top artists</h3>{a}</div><div><h3>Top songs</h3>{t}</div></div>',
                             f'{_n(mu["plays"])} plays from {_n(mu["artists"])} artists · ≈ {_n(mu["hours"])} h'))

    # ------------------------------------------------------------------ subscriptions
    if s.get("subscriptions"):
        su = s["subscriptions"]
        never = su["never_watched"]
        nl = ("".join(f'<span class="chip">{escape(x)}</span>' for x in never[:60])
              + (f'<span class="chip muted">+{len(never) - 60} more</span>' if len(never) > 60 else ""))
        ns = ranked([(_clink(c["channel"], c["channel_id"]), c["videos"], "") for c in su["top_not_subscribed"]],
                    unit=" videos")
        secs.append(_section(
            "subs", "Subscriptions",
            f'<div class="two"><div><h3>Watched a lot, but not subscribed</h3>{ns}</div>'
            f'<div><h3>Subscribed, but never watched here ({len(never)})</h3><div class="chips">{nl}</div>'
            '<p class="muted small">Only counts videos in your watch history, which may not go back to when '
            'you subscribed.</p></div></div>',
            f'You are subscribed to {_n(su["total"])} channels.'))

    # ------------------------------------------------------------------ comments & live chats
    def talk_block(b, noun, plural):
        yrs = b["by_year"]
        chart = columns([str(y) for y, _ in yrs], [n for _, n in yrs], width=560,
                        aria=f"{plural} per year") if len(yrs) > 1 else ""
        parts = [f'<div class="cards mini">{_card(plural, _n(b["total"]), "on " + _n(b["videos"]) + " different videos")}'
                 + (_card("Average length", f'{b.get("avg_words", 0)} words', "") if b.get("avg_words") else "")
                 + "</div>"]
        if chart:
            parts.append(f"<h3>{escape(plural)} per year</h3>{chart}")
        if b.get("first"):
            f = b["first"]
            where = _vlink(f["title"] or _unknown(f["video_id"]), f["video_id"]) if f.get("video_id") else "a video"
            parts.append(f'<h3>Your first {escape(noun)} on record</h3><blockquote>“{escape(f["text"])}”'
                         f'<footer>{_d(f["date"])} · on {where}</footer></blockquote>')
        if b.get("top_videos"):
            rows = [(_vlink(v["title"] or _unknown(v["video_id"]), v["video_id"]), v["count"],
                     v["channel"] or ("" if v["title"] else "title unknown: not in your watch history"))
                    for v in b["top_videos"]]
            parts.append(f"<h3>Where you {('commented' if noun == 'comment' else 'chatted')} the most</h3>"
                         + ranked(rows, unit=f" {plural.lower()}"))
        return "".join(parts)

    talk = []
    if s.get("comments"):
        talk.append(f'<div><h3 class="big">Comments</h3>{talk_block(s["comments"], "comment", "Comments")}</div>')
    if s.get("chats"):
        talk.append(f'<div><h3 class="big">Live chat</h3>{talk_block(s["chats"], "live-chat message", "Messages")}</div>')
    if talk:
        secs.append(_section("talk", "Comments & live chats", f'<div class="two">{"".join(talk)}</div>',
                             "These come from separate files and often go back further than your watch history."))

    # ------------------------------------------------------------------ playlists
    if s.get("playlists"):
        pl = s["playlists"]
        parts = []
        wl = pl.get("watch_later")
        if wl and wl.get("judged"):
            od = wl.get("oldest_waiting")
            if od:
                days = od.get("days") or 0
                wait = f'{days / 365.25:.1f} years' if days >= 365 else f'{days} days'
                sub = f'saved {_d(od["added"])}: {_vlink(od["title"] or _unknown(od["video_id"]), od["video_id"])}'

            parts.append('<div class="cards">'
                         + _card("Watch later, actually watched", f'{wl["share"]}%',
                                 f'{_n(wl["watched"])} of {_n(wl["judged"])} videos you saved while your history was on '
                                 f'({_n(wl["saved"])} saved in total)')
                         + (_card("Longest in the queue", wait, sub) if od else "")
                         + "</div>")
        rows = [(escape(x["name"]), x["videos"],
                 f'last added {_d(x["last_added"])}' if x.get("last_added") else "") for x in pl["playlists"]]
        parts.append("<h3>Your playlists</h3>" + ranked(rows, unit=" videos", limit=8))
        secs.append(_section("playlists", "Playlists & Watch later", "".join(parts)))

    # ------------------------------------------------------------------ library, channel, extras
    extra = []
    if s.get("library"):
        lb = s["library"]
        extra.append(f'<div><h3>Songs saved in your YouTube Music library</h3><p class="muted small">'
                     f'{_n(lb["songs"])} songs by {_n(lb["artists"])} artists</p>'
                     + ranked([(escape(a), n, "") for a, n in lb["top_artists"]], unit=" songs", limit=5) + "</div>")
    if s.get("uploads"):
        up = s["uploads"]
        who = escape(up["channel"]) if up.get("channel") else "your channel"
        cats = ", ".join(f"{escape(k)} ({n})" for k, n in up["categories"])
        priv = ", ".join(f"{escape(k).lower()} {n}" for k, n in up["privacy"])
        extra.append(f'<div><h3>Your channel</h3><p><b>{who}</b> has {_n(up["count"])} uploaded videos ({priv}).</p>'
                     f'<p class="muted small">Categories: {cats}.<br>First upload: {escape(up["first"]["title"] or "")} '
                     f'({_d(up["first"]["date"])}). Latest: {escape(up["latest"]["title"] or "")} '
                     f'({_d(up["latest"]["date"])}).</p></div>')
    ex = s.get("extras", {})
    misc = []
    if ex.get("posts_viewed"):
        misc.append(f'You opened <b>{_n(ex["posts_viewed"])}</b> community posts.')
    if ex.get("playables"):
        games = ", ".join(f'{escape(g)} ({n}×)' for g, n in ex["playables"])
        misc.append(f"Games you played on YouTube Playables: {games}.")
    if misc:
        extra.append('<div><h3>Other activity</h3><p>' + "<br>".join(misc) + "</p></div>")
    if extra:
        secs.append(_section("more-activity", "Library, channel & more", f'<div class="two">{"".join(extra)}</div>'))

    # ------------------------------------------------------------------ notes
    notes = [
        "Watch time is an <b>estimate</b>. Google records when you opened a video, not how long you watched. "
        "WatchLens counts the time until you opened the next video (max 30 min of gap), "
        + ("capped by each video's real length." if s.get("has_durations") else
           "so autoplay, background tabs and pauses can skew it."),
        f'{_n(o["ads"])} ads that appeared in your history were left out.' if o["ads"] else "",
        f'{_n(o["removed"])} videos have since been removed or made private; they count in totals but not in channel stats.'
        if o["removed"] else "",
        "Your history only goes back as far as Google kept it. Paused or deleted history is missing.",
        "Your export had no search history, so there is no search section. Search history may be paused, "
        "or it wasn't ticked in Takeout." if s.get("extras", {}).get("no_search_history") else "",
    ]
    notes_html = "".join(f"<li>{n}</li>" for n in notes if n)
    secs.append(_section("notes", "About these numbers", f'<ul class="notes">{notes_html}</ul>'))

    return _page(title, hero, "".join(secs), s)


CSS = """
:root{--bg:#f7f7f8;--card:#fff;--ink:#16161a;--muted:#6b6b76;--line:#e6e6ea;--accent:#e2483d;--accent2:#ffb4ad;--soft:#fdecea}
@media (prefers-color-scheme:dark){:root{--bg:#121214;--card:#1c1c20;--ink:#f2f2f4;--muted:#9a9aa6;--line:#2c2c33;--accent:#ff6b5e;--accent2:#7a2f29;--soft:#2a1d1c}}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,"Noto Sans",sans-serif}
main{max-width:1060px;margin:0 auto;padding:20px 16px 40px}
header.top{padding:28px 0 8px}
h1{font-size:clamp(1.7rem,4.5vw,2.6rem);line-height:1.15;margin:0 0 6px;letter-spacing:-.02em}
h2{font-size:1.35rem;margin:0 0 12px;letter-spacing:-.01em}
h3{font-size:.95rem;margin:18px 0 8px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:.04em}
.range{color:var(--muted);margin-bottom:16px}
a{color:inherit;text-decoration:none;border-bottom:1px solid var(--line)}a:hover{border-color:var(--accent)}
section{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:20px;margin:18px 0}
.intro{color:var(--muted);margin:-6px 0 8px}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:12px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px;min-width:0}
.hl .card{background:var(--bg)}
.c-label{font-size:.78rem;color:var(--muted);text-transform:uppercase;letter-spacing:.05em;font-weight:600}
.c-value{font-size:1.55rem;font-weight:700;margin:4px 0 2px;line-height:1.2;overflow-wrap:anywhere}
.hl .c-value{font-size:1.15rem}
.c-sub{font-size:.85rem;color:var(--muted);overflow-wrap:anywhere}
.two{display:grid;grid-template-columns:1fr 1fr;gap:28px}
@media (max-width:760px){.two{grid-template-columns:1fr;gap:4px}section{padding:16px}}
ol.ranked{list-style:none;margin:0;padding:0;counter-reset:r}
ol.ranked li{counter-increment:r;padding:7px 0 7px 30px;position:relative;border-bottom:1px dashed var(--line)}
ol.ranked li:before{content:counter(r);position:absolute;left:0;top:7px;width:22px;text-align:right;color:var(--muted);font-variant-numeric:tabular-nums;font-size:.85rem}
ol.ranked li.more{display:none}ol.ranked.open li.more{display:block}
.rk-top{display:flex;justify-content:space-between;gap:10px}
.rk-label{overflow-wrap:anywhere;min-width:0}
.rk-val{white-space:nowrap;font-variant-numeric:tabular-nums;font-weight:600}
.rk-bar{height:6px;background:var(--line);border-radius:3px;margin-top:4px;overflow:hidden}
.rk-bar span{display:block;height:100%;background:var(--accent);border-radius:3px}
.rk-sub{font-size:.8rem;color:var(--muted);margin-top:2px}
button.toggle{margin-top:10px;background:none;border:1px solid var(--line);color:var(--ink);border-radius:999px;padding:6px 14px;font:inherit;font-size:.85rem;cursor:pointer}
svg.chart{width:100%;height:auto;display:block;margin:4px 0 6px}
svg .bar{fill:var(--accent2)}svg .bar.hi{fill:var(--accent)}svg .cell{fill:var(--accent)}
svg .axis{stroke:var(--line)}svg .lbl{fill:var(--muted);font-size:11px;font-family:inherit}
.tbl{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:.92rem}
th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);white-space:nowrap}
td:last-child{white-space:normal}th{color:var(--muted);font-weight:600;font-size:.8rem;text-transform:uppercase}
.num{text-align:right;font-variant-numeric:tabular-nums}
.scroll{overflow-x:auto;-webkit-overflow-scrolling:touch}.scroll svg.chart{min-width:640px}
@media (max-width:760px){.two svg .lbl{font-size:20px}.hide-sm{display:none}th,td{padding:8px 6px}}
.chips{display:flex;flex-wrap:wrap;gap:6px}
.chip{background:var(--soft);border-radius:999px;padding:3px 10px;font-size:.85rem;line-height:1.5}
.chip small{color:var(--muted)}
.muted{color:var(--muted)}.small{font-size:.85rem}
.cards.mini{grid-template-columns:repeat(auto-fill,minmax(150px,1fr));margin-bottom:6px}
h3.big{font-size:1.05rem;color:var(--ink);text-transform:none;letter-spacing:0;margin-top:4px}
blockquote{margin:6px 0 4px;padding:10px 14px;border-left:3px solid var(--accent);background:var(--bg);border-radius:0 10px 10px 0;overflow-wrap:anywhere}
blockquote footer{font-size:.82rem;color:var(--muted);margin-top:4px;text-align:left;padding:0}
.day-controls{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:4px 0 10px}
.day-controls button,.day-controls input,#d-years button{font:inherit;font-size:.9rem;background:var(--card);color:var(--ink);border:1px solid var(--line);border-radius:999px;padding:6px 14px;cursor:pointer}
.day-controls input{border-radius:10px;padding:5px 10px;color-scheme:light dark}
#d-years{margin-bottom:6px}#d-years button.on{background:var(--accent);border-color:var(--accent);color:#fff}
svg.cal{min-width:720px}svg.cal .day{fill:var(--accent);cursor:pointer}svg.cal .day.none{fill:var(--line);fill-opacity:.5;cursor:default}
svg.cal .day.sel{stroke:var(--ink);stroke-width:2}
#d-panel{margin-top:10px}.d-head{font-weight:700;font-size:1.05rem}.d-sub{color:var(--muted);font-size:.88rem;margin-bottom:6px}
ol.d-list{list-style:none;margin:0;padding:0;max-height:560px;overflow-y:auto;border-top:1px solid var(--line)}
ol.d-list li{display:grid;grid-template-columns:52px 1fr auto;gap:10px;padding:7px 2px;border-bottom:1px dashed var(--line);align-items:baseline}
.d-time{color:var(--muted);font-variant-numeric:tabular-nums;font-size:.88rem}.d-title{overflow-wrap:anywhere}
.d-ch{display:block;color:var(--muted);font-size:.8rem}.d-min{color:var(--muted);font-size:.8rem;white-space:nowrap}
.tag{font-size:.7rem;border-radius:999px;padding:1px 7px;margin-left:6px;background:var(--soft);color:var(--accent);font-weight:600;vertical-align:middle}
ul.notes{margin:0;padding-left:20px;color:var(--muted)}ul.notes li{margin:6px 0}
code{background:var(--soft);padding:1px 5px;border-radius:4px;font-size:.88em}
nav.toc{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0 0}
nav.toc a{font-size:.85rem;border:1px solid var(--line);border-radius:999px;padding:3px 11px;background:var(--card)}
footer{color:var(--muted);font-size:.85rem;text-align:center;padding:16px 0}
.badge{display:inline-block;border:1px solid var(--line);border-radius:999px;padding:4px 12px;background:var(--card);margin-bottom:8px}
@media print{section{break-inside:avoid}button.toggle{display:none}ol.ranked li.more{display:block}}
"""

JS = r"""
(function(){
  var el=document.getElementById('d-data'); if(!el) return;
  var D=JSON.parse(el.textContent), days=D.days, chans=D.channels, keys=Object.keys(days).sort();
  if(!keys.length) return;
  var pick=document.getElementById('d-pick'), cal=document.getElementById('d-cal'),
      panel=document.getElementById('d-panel'), yearsBox=document.getElementById('d-years');
  var MON=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  var WD=['Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday'];
  var NS='http://www.w3.org/2000/svg', cur=null, curYear=null;
  pick.min=keys[0]; pick.max=keys[keys.length-1];
  function parse(k){var p=k.split('-');return new Date(Date.UTC(+p[0],+p[1]-1,+p[2]));}
  function key(d){return d.toISOString().slice(0,10);}
  function pretty(k){var d=parse(k);return WD[d.getUTCDay()]+', '+d.getUTCDate()+' '+MON[d.getUTCMonth()]+' '+d.getUTCFullYear();}
  function mk(tag,attrs,text){var e=document.createElementNS(NS,tag);for(var a in attrs)e.setAttribute(a,attrs[a]);if(text!=null)e.textContent=text;return e;}
  function h(tag,cls,text){var e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=text;return e;}
  var years=[];keys.forEach(function(k){var y=+k.slice(0,4);if(years.indexOf(y)<0)years.push(y);});
  years.forEach(function(y){var b=h('button',null,String(y));b.type='button';b.onclick=function(){
      var ks=keys.filter(function(k){return +k.slice(0,4)===y;});select(ks[ks.length-1]);};
    b.dataset.y=y;yearsBox.appendChild(b);});
  function drawYear(y){
    curYear=y;while(cal.firstChild)cal.removeChild(cal.firstChild);
    var c=14,left=30,top=18,start=Date.UTC(y,0,1),off=(new Date(start).getUTCDay()+6)%7;
    var max=1;keys.forEach(function(k){if(+k.slice(0,4)===y)max=Math.max(max,days[k].length);});
    cal.setAttribute('viewBox','0 0 '+(left+54*c)+' '+(top+7*c+4));
    ['Mon','','Wed','','Fri','',''].forEach(function(t,i){if(t)cal.appendChild(mk('text',{x:left-6,y:top+i*c+10,'text-anchor':'end','class':'lbl'},t));});
    for(var d=new Date(start);d.getUTCFullYear()===y;d=new Date(d.getTime()+864e5)){
      var doy=Math.round((d.getTime()-start)/864e5),wk=Math.floor((doy+off)/7),wd=(d.getUTCDay()+6)%7,k=key(d);
      if(d.getUTCDate()===1)cal.appendChild(mk('text',{x:left+wk*c,y:top-6,'class':'lbl'},MON[d.getUTCMonth()]));
      var n=days[k]?days[k].length:0;
      var r=mk('rect',{x:left+wk*c+1,y:top+wd*c+1,width:c-2,height:c-2,rx:2,'class':'day'+(n?'':' none'),'data-k':k});
      if(n){r.setAttribute('fill-opacity',(0.15+0.85*Math.pow(n/max,0.6)).toFixed(2));
        r.addEventListener('click',(function(kk){return function(){select(kk);};})(k));}
      r.appendChild(mk('title',{},pretty(k)+': '+n+' video'+(n===1?'':'s')));
      cal.appendChild(r);}
    Array.prototype.forEach.call(yearsBox.children,function(b){b.className=(+b.dataset.y===y)?'on':'';});
  }
  function fmtMin(m){return m>=60?(Math.floor(m/60)+' h '+(m%60)+' min'):(m+' min');}
  function select(k){
    if(!k)return;cur=k;pick.value=k;var y=+k.slice(0,4);if(y!==curYear&&years.indexOf(y)>=0)drawYear(y);
    var old=cal.querySelector('.sel');if(old)old.classList.remove('sel');
    var cell=cal.querySelector('[data-k="'+k+'"]');
    if(cell){cell.classList.add('sel');var sc=cal.parentNode,r=cell.getBoundingClientRect(),cr=sc.getBoundingClientRect();
      if(r.left<cr.left||r.right>cr.right)sc.scrollLeft+=(r.left-cr.left)-cr.width/2;}
    while(panel.firstChild)panel.removeChild(panel.firstChild);
    var list=days[k]||[];panel.appendChild(h('div','d-head',pretty(k)));
    if(!list.length){panel.appendChild(h('div','d-sub','Nothing in your history on this day.'));return;}
    var mins=0,cc={};list.forEach(function(e){mins+=e[5];if(e[2]>=0)cc[e[2]]=(cc[e[2]]||0)+1;});
    var top=Object.keys(cc).sort(function(a,b){return cc[b]-cc[a];})[0];
    panel.appendChild(h('div','d-sub',list.length+' video'+(list.length===1?'':'s')+' · ≈ '+fmtMin(mins)+
      (top!==undefined?' · mostly '+chans[top]+' ('+cc[top]+')':'')));
    var ol=h('ol','d-list');
    list.forEach(function(e){
      var li=document.createElement('li'),hh=Math.floor(e[0]/60),mm=e[0]%60;
      li.appendChild(h('span','d-time',(hh<10?'0':'')+hh+':'+(mm<10?'0':'')+mm));
      var t=h('span','d-title'),a;
      if(e[3]){a=document.createElement('a');a.href='https://www.youtube.com/watch?v='+encodeURIComponent(e[3]);
        a.target='_blank';a.rel='noreferrer';a.textContent=e[1];t.appendChild(a);}else t.appendChild(document.createTextNode(e[1]));
      if(e[4]===1)t.appendChild(h('span','tag','music'));
      if(e[2]>=0)t.appendChild(h('span','d-ch',chans[e[2]]));
      li.appendChild(t);li.appendChild(h('span','d-min','≈ '+e[5]+' min'));ol.appendChild(li);});
    panel.appendChild(ol);
  }
  function step(dir){var i=keys.indexOf(cur);if(i<0){i=0;while(i<keys.length&&keys[i]<cur)i++;if(dir<0)i--;}else i+=dir;
    if(i>=0&&i<keys.length)select(keys[i]);}
  document.getElementById('d-prev').onclick=function(){step(-1);};
  document.getElementById('d-next').onclick=function(){step(1);};
  document.getElementById('d-busiest').onclick=function(){select(keys.reduce(function(a,b){return days[b].length>days[a].length?b:a;}));};
  document.getElementById('d-random').onclick=function(){select(keys[Math.floor(Math.random()*keys.length)]);};
  pick.addEventListener('change',function(){if(pick.value)select(pick.value);});
  drawYear(+keys[keys.length-1].slice(0,4));select(keys[keys.length-1]);
})();
document.querySelectorAll('button.toggle').forEach(function(b){
  var list=b.previousElementSibling, label=b.textContent;
  b.addEventListener('click',function(){var o=list.classList.toggle('open');b.textContent=o?'Show less':label;});
});
"""


def _page(title: str, hero: str, body: str, s: dict) -> str:
    toc_items = [("highlights", "Highlights"), ("channels", "Channels"), ("habits", "Habits"),
                 ("timeline", "Over time"), ("days", "Day by day"), ("rewatched", "On repeat"), ("categories", "Categories"),
                 ("searches", "Searches"), ("music", "Music"), ("subs", "Subscriptions"), ("talk", "Comments"),
                 ("playlists", "Playlists"), ("more-activity", "More"), ("notes", "Notes")]
    toc = "".join(f'<a href="#{k}">{v}</a>' for k, v in toc_items if f'id="{k}"' in body)
    generated = s.get("generated_at", "")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:">
<meta name="referrer" content="no-referrer">
<title>{escape(title)}</title>
<style>{CSS}</style></head>
<body><main>
<header class="top"><h1>{escape(title)}</h1>{hero}<nav class="toc">{toc}</nav></header>
{body}
<footer><div class="badge">{escape(CREDIT)} · WatchLens v{__version__}</div><br>
Generated on your own computer{(" on " + _d(generated)) if generated else ""}. This page makes no network requests
and contains your personal viewing history, so share it with care.<br>
WatchLens is an independent open-source tool, not affiliated with YouTube, Google or Anthropic.</footer>
</main><script>{JS}</script></body></html>"""

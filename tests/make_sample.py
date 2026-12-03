"""Generate a realistic *fake* Google Takeout export for testing and demos.

    python tests/make_sample.py sample-takeout.zip

All channels, videos and searches are invented.
"""

from __future__ import annotations

import csv
import io
import json
import random
import sys
import zipfile
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))

CHANNELS = [
    "Pixel Forge", "The Curious Engineer", "Chai & Code", "Orbit Lab", "Slow Kitchen",
    "Neural Notes", "Midnight Speedruns", "Paper Planes Physics", "Desi Debug", "Lo-Fi Lanterns",
    "Mountain Miles", "Quiet Chess", "Rust in Peace", "History in 10", "Byte Sized Math",
    "The Garage Tinkerer", "Monsoon Travels", "Cricket Corner Daily", "Cartoon Recap Room", "Signal & Noise",
    "Retro Arcade Club", "Tiny Homes Tour", "Startup Diaries", "Street Food Walks", "Data Dojo",
] + [f"Random Channel {i}" for i in range(1, 400)]
ARTISTS = ["Sitar Skyline - Topic", "Neon Monsoon - Topic", "The Velvet Rickshaws - Topic",
           "Kavya Rao - Topic", "Blue Ghat - Topic", "Static Bloom - Topic"]
WORDS = ["how", "to", "build", "best", "explained", "tutorial", "python", "garden", "model",
         "rocket", "recipe", "travel", "vlog", "review", "2025", "vs", "beginners", "guide",
         "in 10 minutes", "deep dive", "why", "secret", "history", "of", "the", "cheap", "setup"]
SEARCHES = ["how volcanoes work", "easy pasta recipe", "lofi beats to study", "rust ownership tutorial",
            "chess openings for beginners", "how bridges are built", "football highlights",
            "kubernetes basics", "beginner guitar chords", "budget travel tips", "space telescope news",
            "home workout no equipment", "learn spanish fast", "origami crane"]


def cid(i: int) -> str:
    rnd = random.Random(i)
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
    return "UC" + "".join(rnd.choice(alphabet) for _ in range(22))


def vid(rnd: random.Random) -> str:
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
    return "".join(rnd.choice(alphabet) for _ in range(11))


def generate(seed: int = 7, start=datetime(2023, 1, 1, tzinfo=IST), days: int = 1060):
    rnd = random.Random(seed)
    weights = [1 / (i + 1) ** 1.1 for i in range(len(CHANNELS))]
    videos_by_channel = {c: [(vid(rnd), " ".join(rnd.sample(WORDS, 5)).capitalize()) for _ in range(40)]
                         for c in CHANNELS}
    songs = {a: [(vid(rnd), f"Song {n}") for n in range(1, 12)] for a in ARTISTS}
    favourites = [videos_by_channel["Lo-Fi Lanterns"][0], videos_by_channel["Chai & Code"][3]]

    watches, searches = [], []
    for d in range(days):
        day = start + timedelta(days=d)
        if rnd.random() < 0.12:
            continue  # day off
        sessions = rnd.choice([1, 1, 2, 2, 3])
        for _ in range(sessions):
            hour = rnd.choices(range(24), weights=[3, 2, 1, .5, .3, .2, .5, 1, 2, 2, 2, 2, 3, 3, 2, 2,
                                                   2, 3, 4, 5, 6, 7, 7, 5])[0]
            t = day.replace(hour=hour, minute=rnd.randrange(60), second=rnd.randrange(60))
            for _ in range(rnd.choice([1, 2, 3, 5, 8, 12]) + (25 if rnd.random() < 0.004 else 0)):
                r = rnd.random()
                if r < 0.07:
                    a = rnd.choice(ARTISTS)
                    v, title = rnd.choice(songs[a])
                    watches.append(dict(t=t, v=v, title=title, ch=a, cid=cid(1000 + ARTISTS.index(a)), music=True))
                elif r < 0.09:
                    watches.append(dict(t=t, v=vid(rnd), title="Brand new phone ad", ch="Some Advertiser",
                                        cid=cid(999), ad=True))
                elif r < 0.10:
                    watches.append(dict(t=t, v=vid(rnd), title=None, ch=None, cid=None))
                elif r < 0.115:
                    v, title = rnd.choice(favourites)
                    ch = "Lo-Fi Lanterns" if v == favourites[0][0] else "Chai & Code"
                    watches.append(dict(t=t, v=v, title=title, ch=ch, cid=cid(CHANNELS.index(ch))))
                else:
                    i = rnd.choices(range(len(CHANNELS)), weights=weights)[0]
                    if CHANNELS[i] == "Neural Notes" and d < 700:
                        i = 0  # a channel discovered late, for the "newest obsession" card
                    c = CHANNELS[i]
                    v, title = rnd.choice(videos_by_channel[c])
                    watches.append(dict(t=t, v=v, title=title, ch=c, cid=cid(i)))
                t += timedelta(seconds=rnd.randint(60, 1500))
            if rnd.random() < 0.35:
                searches.append(dict(t=t - timedelta(minutes=1), q=rnd.choice(SEARCHES)))
    return watches, searches


def extra_activity(start=datetime(2023, 3, 1, tzinfo=IST)):
    """Non-video entries real exports contain: community posts, surveys, playables."""
    out = []
    for i in range(40):
        t = (start + timedelta(days=i * 7)).astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        if i % 4 == 0:
            out.append({"header": "YouTube", "title": "Viewed a post that is no longer available", "time": t,
                        "products": ["YouTube"], "activityControls": ["YouTube watch history"]})
        elif i % 4 == 1:
            out.append({"header": "YouTube", "title": f"Viewed https://www.youtube.com/post/Ugkx{i:030d}",
                        "titleUrl": f"https://www.youtube.com/post/Ugkx{i:030d}", "time": t,
                        "products": ["YouTube"], "activityControls": ["YouTube watch history"]})
        elif i % 4 == 2:
            out.append({"header": "YouTube", "title": "Answered survey question", "time": t,
                        "products": ["YouTube"], "activityControls": ["YouTube watch history"]})
        else:
            out.append({"header": "YouTube", "title": "Played Cosmic Farm", "time": t,
                        "titleUrl": "https://www.youtube.com/playables/Ugkx5vA8l", "products": ["YouTube"],
                        "activityControls": ["YouTube watch history"]})
    return out


def to_json(watches, searches):
    wj, sj = [], []
    for w in sorted(watches, key=lambda x: x["t"], reverse=True):  # Takeout lists newest first
        e = {"header": "YouTube Music" if w.get("music") else "YouTube",
             "time": w["t"].astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
             "products": ["YouTube"], "activityControls": ["YouTube watch history"]}
        if w["ch"] is None:
            e["title"] = f"Watched https://www.youtube.com/watch?v={w['v']}"
            e["titleUrl"] = f"https://www.youtube.com/watch?v={w['v']}"
        else:
            host = "music.youtube.com" if w.get("music") else "www.youtube.com"
            e["title"] = f"Watched {w['title']}"
            e["titleUrl"] = f"https://{host}/watch?v={w['v']}"
            e["subtitles"] = [{"name": w["ch"], "url": f"https://www.youtube.com/channel/{w['cid']}"}]
        if w.get("ad"):
            e["details"] = [{"name": "From Google Ads"}]
        wj.append(e)
    for s in sorted(searches, key=lambda x: x["t"], reverse=True):
        sj.append({"header": "YouTube", "title": f"Searched for {s['q']}",
                   "titleUrl": "https://www.youtube.com/results?search_query=" + s["q"].replace(" ", "+"),
                   "time": s["t"].astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
                   "products": ["YouTube"], "activityControls": ["YouTube search history"]})
    return wj, sj


def to_html(watches, date_style="us"):
    """Mimic Takeout's watch-history.html (times written in local IST)."""
    out = ['<html><head><style>.x{}</style></head><body><div class="mdl-grid">']
    for w in sorted(watches, key=lambda x: x["t"], reverse=True):
        t = w["t"].astimezone(IST)
        if date_style == "us":   # newer exports put a narrow no-break space before AM/PM
            h12 = t.hour % 12 or 12
            ds = f"{t:%b} {t.day}, {t.year}, {h12}:{t:%M:%S}\u202f{t:%p} IST"
        else:
            ds = f"{t.day} {t:%b} {t.year}, {t:%H:%M:%S} IST"
        if w["ch"] is None:
            body = f'Watched <a href="https://www.youtube.com/watch?v={w["v"]}">https://www.youtube.com/watch?v={w["v"]}</a><br>{ds}<br>'
        else:
            body = (f'Watched <a href="https://www.youtube.com/watch?v={w["v"]}">{w["title"]}</a><br>'
                    f'<a href="https://www.youtube.com/channel/{w["cid"]}">{w["ch"]}</a><br>{ds}<br>')
        cap = "<b>Products:</b><br>&emsp;YouTube<br>"
        if w.get("ad"):
            cap += "<b>Details:</b><br>&emsp;From Google Ads<br>"
        out.append(
            '<div class="outer-cell mdl-cell mdl-cell--12-col mdl-shadow--2dp"><div class="mdl-grid">'
            f'<div class="header-cell mdl-cell mdl-cell--12-col"><p class="mdl-typography--title">'
            f'{"YouTube Music" if w.get("music") else "YouTube"}<br></p></div>'
            f'<div class="content-cell mdl-cell mdl-cell--6-col mdl-typography--body-1">{body}</div>'
            '<div class="content-cell mdl-cell mdl-cell--6-col mdl-typography--body-1 mdl-typography--text-right"></div>'
            f'<div class="content-cell mdl-cell mdl-cell--12-col mdl-typography--caption">{cap}</div>'
            '</div></div>')
    out.append("</div></body></html>")
    return "".join(out)


def _csv(rows):
    buf = io.StringIO()
    csv.writer(buf).writerows(rows)
    return buf.getvalue()


def other_csvs(watches):
    """comments, live chats, playlists, music library, own channel, uploads."""
    rnd = random.Random(3)
    me = cid(777)
    vids = [w for w in watches if w["ch"] and not w.get("ad")]
    files = {}
    rows = [["Comment ID", "Channel ID", "Comment create timestamp", "Price", "Parent comment ID", "Post ID",
             "Video ID", "Comment text", "Top-level comment ID"]]
    for i in range(60):
        w = rnd.choice(vids[:200]) if i % 3 else vids[5]
        text = ('{"text":"Great video "},{"text":"@Someone","mention":{"externalChannelId":"UCx"}},{"text":" thanks!"}'
                if i == 0 else json.dumps({"text": f"comment number {i}"}))
        rows.append([f"Ugx{i:020d}", me, (w["t"] + timedelta(minutes=3)).astimezone(timezone.utc).isoformat(),
                     "0", "", "", w["v"], text, ""])
    rows.append([f"Ugx{999:020d}", me, "2019-05-01T10:00:00.000000+00:00", "0", "", "", "OLDvideo123",
                 json.dumps({"text": "my first ever comment"}), ""])
    files["comments/comments.csv"] = _csv(rows)
    rows = [["Live chat ID", "Channel ID", "Live chat create timestamp", "Price", "Video ID", "Live chat text",
             "Message was sponsorships gift redemption", "Sponsorships gift size", "Purchase was charitable donation"]]
    for i in range(30):
        rows.append([f"UgwChat{i:015d}", me, f"2024-0{1 + i % 9}-1{i % 9}T20:00:00.000000+00:00", "0",
                     vids[i % 3]["v"], json.dumps({"text": f"hello stream {i}"}), "", "", ""])
    files["live chats/live chats.csv"] = _csv(rows)
    wl = [["Video ID", "Playlist video creation timestamp"]]
    for i, w in enumerate(vids[100:140]):  # saved shortly before watching, so some count as watched
        wl.append([w["v"], (w["t"] - timedelta(days=2)).astimezone(timezone.utc).isoformat()])
    wl.append(["NEVERwatch1", "2023-02-01T10:00:00+00:00"])
    files["playlists/Watch later videos.csv"] = _csv(wl)
    files["playlists/Study videos.csv"] = _csv([["Video ID", "Playlist video creation timestamp"]] +
                                               [[w["v"], "2024-05-01T10:00:00+00:00"] for w in vids[:12]])
    files["music (library and uploads)/music library songs.csv"] = _csv(
        [["Video ID", "Song Title", "Album Title", "Artist Name 1", "Artist Name 2"]] +
        [[f"song{i:07d}", f"Song {i}", "Album", ["Kavya Rao", "Blue Ghat", "Static Bloom"][i % 3], ""] for i in range(20)])
    files["channels/channel.csv"] = _csv([["Channel ID", "Channel title (Original)", "Channel visibility"],
                                         [me, "My Test Channel", "Public"]])
    files["Video metadata/videos.csv"] = _csv(
        [["Video ID", "Approx duration (ms)", "Video category", "Video description (original)", "Channel ID",
          "Video title (original)", "Privacy", "Video state", "Video create timestamp", "Video publish timestamp"],
         ["MYupload001", "0", "Gaming", "multi\nline\ndescription", me, "My first upload", "Public", "Uploaded",
          "2017-03-10T15:19:04+00:00", ""],
         ["MYupload002", "0", "Education", "", me, "Second upload", "Private", "Uploaded",
          "2020-06-28T10:00:00+00:00", ""]])
    return files


def subscriptions_csv():
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Channel Id", "Channel Url", "Channel Title"])
    for i in [0, 1, 2, 3, 4, 7, 9, 12, 15, 20, 60, 61, 62, 63]:
        w.writerow([cid(i), f"http://www.youtube.com/channel/{cid(i)}", CHANNELS[i]])
    w.writerow([cid(500), f"http://www.youtube.com/channel/{cid(500)}", "Gym Motivation Never Watched"])
    return buf.getvalue()


def write_zip(path: str, include_myactivity_duplicate: bool = True, **kw):
    watches, searches = generate(**kw)
    wj, sj = to_json(watches, searches)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        base = "Takeout/YouTube and YouTube Music/"
        z.writestr(base + "history/watch-history.json", json.dumps(wj + extra_activity(), ensure_ascii=False))
        for name, content in other_csvs(watches).items():
            z.writestr(base + name, content)
        z.writestr(base + "history/search-history.json", json.dumps(sj, ensure_ascii=False))
        z.writestr(base + "subscriptions/subscriptions.csv", subscriptions_csv())
        z.writestr("Takeout/archive_browser.html", "<html><body>Archive overview</body></html>")
        if include_myactivity_duplicate:  # people who also tick "My Activity" get the same events twice
            z.writestr("Takeout/My Activity/YouTube/MyActivity.json", json.dumps(wj + sj, ensure_ascii=False))
    return watches, searches


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "sample-takeout.zip"
    w, s = write_zip(out)
    print(f"wrote {out}: {len(w)} watches, {len(s)} searches (all fake)")

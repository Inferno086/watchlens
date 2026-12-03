"""Find and parse the useful files inside a Google Takeout export.

Accepts any of:
  * the downloaded ``takeout-*.zip`` (or several of them),
  * the unzipped ``Takeout`` folder,
  * a single ``watch-history.json`` / ``.html`` / ``search-history`` / ``subscriptions.csv``.

Files are recognised by their *content*, not their names, so exports made in
any language work (folder and file names are translated by Google).
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import zipfile
from datetime import datetime, timezone, tzinfo
from html.parser import HTMLParser
from collections import Counter
from typing import Dict, Iterable, Iterator, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

from .models import Bundle, LibrarySong, Message, PlaylistItem, Search, Subscription, Upload, Watch

CHANNEL_ID_RE = re.compile(r"^UC[\w-]{22}$")
SPACES = "    "  # no-break and thin spaces Google puts in dates


# --------------------------------------------------------------------------- files

def _iter_files(paths: Iterable[str]) -> Iterator[Tuple[str, bytes]]:
    """Yield (display_name, raw_bytes) for every candidate file in the inputs."""
    wanted = (".json", ".html", ".csv")
    for path in paths:
        if os.path.isdir(path):
            for root, _dirs, files in os.walk(path):
                for name in sorted(files):
                    full = os.path.join(root, name)
                    if name.lower().endswith(".zip"):
                        if os.path.isdir(os.path.splitext(full)[0]):
                            continue  # already unzipped next to it: read the folder only
                        yield from _iter_zip(full)
                    elif name.lower().endswith(wanted):
                        with open(full, "rb") as fh:
                            yield os.path.relpath(full, path), fh.read()
        elif path.lower().endswith(".zip"):
            yield from _iter_zip(path)
        elif os.path.isfile(path):
            with open(path, "rb") as fh:
                yield os.path.basename(path), fh.read()
        else:
            raise FileNotFoundError(f"Not found: {path}")


def _iter_zip(path: str) -> Iterator[Tuple[str, bytes]]:
    with zipfile.ZipFile(path) as zf:
        for info in zf.infolist():
            name = info.filename
            low = name.lower()
            if info.is_dir() or not low.endswith((".json", ".html", ".csv")):
                continue
            # Skip obviously irrelevant big things (e.g. Gmail, Drive) if user exported everything.
            if info.file_size > 400 * 1024 * 1024:
                continue
            yield f"{os.path.basename(path)}:{name}", zf.read(info)


# --------------------------------------------------------------------------- helpers

def _video_id(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    try:
        q = parse_qs(urlparse(url).query)
    except ValueError:
        return None
    vid = q.get("v", [None])[0]
    return vid


def _channel_id(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    m = re.search(r"/channel/(UC[\w-]{22})", url)
    return m.group(1) if m else None


def _search_query(url: Optional[str]) -> Optional[str]:
    if not url or "search_query=" not in url:
        return None
    q = parse_qs(urlparse(url).query).get("search_query", [None])[0]
    return q.strip() if q else None


def _is_watch_url(url: Optional[str]) -> bool:
    return bool(url) and "youtube.com/watch" in url


def _first_word(t: str) -> str:
    parts = re.split(r"[\s%s]+" % SPACES, t.strip(), maxsplit=1)
    return parts[0] if parts else ""


def _last_word(t: str) -> str:
    parts = re.split(r"[\s%s]+" % SPACES, t.strip())
    return parts[-1] if parts else ""


def _common_affixes(titles: List[str]) -> Tuple[str, str]:
    """Find the translated 'Watched ' prefix (or suffix, in some languages).

    Every title in the JSON looks like "<prefix><video title><suffix>" where the
    prefix/suffix is the same translated phrase. We take the titles that share the
    most common first (or last) word, find what they have in common, and cut it back
    to a whitespace boundary so we never eat part of a real title. Using the majority
    (not all titles) keeps one odd entry from breaking the detection.
    """
    titles = [t for t in titles if t]
    if not titles:
        return "", ""
    if len(titles) == 1:
        return ("Watched " if titles[0].startswith("Watched ") else ""), ""

    def majority(key):
        word, n = Counter(key(t) for t in titles).most_common(1)[0]
        return [t for t in titles if key(t) == word] if word and n >= 0.6 * len(titles) and n >= 2 else []

    def trim_prefix(p: str) -> str:
        cut = max(p.rfind(c) for c in " " + SPACES)
        return p[: cut + 1] if cut >= 0 else ""

    def trim_suffix(x: str) -> str:
        idx = [x.find(c) for c in " " + SPACES if x.find(c) >= 0]
        return x[min(idx):] if idx else ""

    pre_set, suf_set = majority(_first_word), majority(_last_word)
    prefix = trim_prefix(os.path.commonprefix(pre_set)) if pre_set else ""
    suffix = trim_suffix(os.path.commonprefix([t[::-1] for t in suf_set])[::-1]) if suf_set else ""
    if len(prefix) > 30:
        prefix = ""
    if len(suffix) > 30:
        suffix = ""
    return prefix, suffix


def _strip(title: str, prefix: str, suffix: str) -> str:
    if prefix and title.startswith(prefix):
        title = title[len(prefix):]
    if suffix and title.endswith(suffix):
        title = title[: -len(suffix)]
    return title.strip()


def _parse_iso(ts: str) -> Optional[datetime]:
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None


# --------------------------------------------------------------------------- JSON

def _looks_like_activity(data) -> bool:
    return (
        isinstance(data, list)
        and data
        and isinstance(data[0], dict)
        and "time" in data[0]
        and ("header" in data[0] or "products" in data[0])
    )


def _parse_activity_json(data: list):
    """Returns (watches, searches, post-view keys, playable-play keys)."""
    watch_rows, no_url_rows, searches = [], [], []
    posts, play_rows = [], []
    for e in data:
        if not isinstance(e, dict):
            continue
        url = e.get("titleUrl")
        t = _parse_iso(e.get("time", ""))
        if t is None:
            continue
        q = _search_query(url)
        if q:
            searches.append(Search(time=t, query=q))
            continue
        if url:
            if _is_watch_url(url):
                watch_rows.append(e)
            elif "/post/" in url:
                posts.append(e)
            elif "/playables/" in url:
                play_rows.append(e)
            # anything else (likes, "Visited YouTube Music", ...) is ignored
        elif e.get("header") in ("YouTube", "YouTube Music"):
            no_url_rows.append(e)

    # Learn the translated "Watched " wording from entries that still have a channel.
    sample = [e.get("title", "") for e in watch_rows if e.get("subtitles")][:5000]
    prefix, suffix = _common_affixes(sample)
    watch_word = Counter(_first_word(t) for t in sample).most_common(1)[0][0] if sample else "Watched"
    post_word = Counter(_first_word(e.get("title", "")) for e in posts).most_common(1)[0][0] if posts else "Viewed"

    # Entries without a link: ads, "Watched a video that has been removed",
    # "Viewed a post that is no longer available", surveys, tools... Keep only the
    # ads and the removed videos (same verb as normal watches) as watches.
    post_keys = {(e["time"], e.get("titleUrl")) for e in posts}
    for e in no_url_rows:
        w = _first_word(e.get("title", ""))
        if e.get("details") or w == watch_word:
            watch_rows.append(e)
        elif w == post_word:
            post_keys.add((e["time"], e.get("title")))

    play_keys = set()
    for e in play_rows:
        name = e.get("title", "")
        fw = _first_word(name)
        play_keys.add((e["time"], name[len(fw):].strip() if fw and len(fw) < len(name) else name))

    watches: List[Watch] = []
    for e in watch_rows:
        url = e.get("titleUrl")
        subs = e.get("subtitles") or []
        channel = subs[0].get("name") if subs else None
        ch_url = subs[0].get("url") if subs else None
        vid = _video_id(url)
        title = _strip(e.get("title", ""), prefix, suffix)
        if channel is None:  # removed / private video: title is just the URL or a placeholder
            title = "(removed or private video)"
        header = e.get("header", "")
        product = "YouTube Music" if (header == "YouTube Music" or (url and "music.youtube.com" in url)) else "YouTube"
        watches.append(Watch(
            time=_parse_iso(e["time"]),
            video_id=vid,
            title=title,
            channel=channel,
            channel_id=_channel_id(ch_url),
            product=product,
            is_ad=bool(e.get("details")),  # the only "details" Google adds here is "From Google Ads"
        ))
    return watches, searches, post_keys, play_keys


# --------------------------------------------------------------------------- HTML

class _TakeoutHTML(HTMLParser):
    """Parses the HTML version of My Activity / watch-history.html."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.entries = []          # dicts: header, links[(href, text)], texts[], caption
        self._cur = None
        self._depth = 0            # div depth inside current outer-cell
        self._zone = None          # 'header' | 'body' | 'caption' | None
        self._zone_depth = 0
        self._link = None
        self._text = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class", "") or ""
        if tag == "div":
            if "outer-cell" in cls:
                self._flush()
                self._cur = {"header": "", "links": [], "texts": [], "caption": ""}
                self._depth = 0
            if self._cur is not None:
                self._depth += 1
                if self._zone is None:
                    if "header-cell" in cls:
                        self._zone, self._zone_depth = "header", self._depth
                    elif "content-cell" in cls and "caption" in cls:
                        self._zone, self._zone_depth = "caption", self._depth
                    elif "content-cell" in cls and "text-right" not in cls and not self._cur["texts"] and not self._cur["links"]:
                        self._zone, self._zone_depth = "body", self._depth
                        self._text = []
        elif tag == "a" and self._zone == "body":
            self._link = [a.get("href", ""), ""]
        elif tag == "br" and self._zone == "body":
            self._end_segment()

    def handle_endtag(self, tag):
        if tag == "a" and self._link is not None:
            self._cur["links"].append(tuple(self._link))
            self._link = None
        elif tag == "div" and self._cur is not None:
            if self._zone and self._depth == self._zone_depth:
                if self._zone == "body":
                    self._end_segment()
                self._zone = None
            self._depth -= 1
            if self._depth == 0:
                self._flush()

    def handle_data(self, data):
        if self._cur is None:
            return
        if self._zone == "header":
            self._cur["header"] += data
        elif self._zone == "caption":
            self._cur["caption"] += data
        elif self._zone == "body":
            if self._link is not None:
                self._link[1] += data
            else:
                self._text.append(data)

    def _end_segment(self):
        seg = "".join(self._text).strip(" " + SPACES)
        if seg:
            self._cur["texts"].append(seg)
        self._text = []

    def _flush(self):
        if self._cur is not None and (self._cur["links"] or self._cur["texts"]):
            self.entries.append(self._cur)
        self._cur = None
        self._zone = None


_HTML_DATE_FORMATS = [
    "%b %d, %Y, %I:%M:%S %p",   # Dec 3, 2026, 7:40:12 PM   (en-US)
    "%d %b %Y, %H:%M:%S",       # 3 Dec 2026, 19:40:12      (en-GB / en-IN)
    "%d %b %Y, %I:%M:%S %p",    # 3 Dec 2026, 7:40:12 pm
    "%b %d, %Y, %H:%M:%S",
    "%d %B %Y, %H:%M:%S",
    "%B %d, %Y, %I:%M:%S %p",
    "%Y-%m-%d %H:%M:%S",
]


def _parse_html_date(text: str, tz: tzinfo) -> Optional[datetime]:
    s = text
    for c in SPACES:
        s = s.replace(c, " ")
    s = re.sub(r"\s+", " ", s).strip()
    # Drop the trailing timezone label ("IST", "GMT+05:30", "PDT" ...). Times are in the
    # account's local zone, which we take to be the zone the report uses.
    s = re.sub(r"\s+(?:[A-Z]{2,5}|GMT[+-]?[\d:]*|UTC[+-]?[\d:]*)$", "", s)
    s = s.replace("Sept", "Sep")
    for fmt in _HTML_DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).replace(tzinfo=tz)
        except ValueError:
            continue
    return None


def _parse_activity_html(raw: str, tz: tzinfo) -> Tuple[List[Watch], List[Search], int]:
    p = _TakeoutHTML()
    p.feed(raw)
    # The verb before a normal watch ("Watched", translated) tells us which link-less
    # entries are removed videos rather than surveys, posts and so on.
    verbs = Counter(_first_word(e["texts"][0]) for e in p.entries
                    if e["links"] and _is_watch_url(e["links"][0][0]) and len(e["texts"]) >= 2)
    watch_word = verbs.most_common(1)[0][0] if verbs else "Watched"
    watches, searches, bad_dates = [], [], 0
    for e in p.entries:
        links = e["links"]
        texts = e["texts"]
        if not texts:
            continue
        t = _parse_html_date(texts[-1], tz)
        if t is None:
            bad_dates += 1
            continue
        first_url = links[0][0] if links else None
        q = _search_query(first_url)
        if q:
            searches.append(Search(time=t, query=q))
            continue
        is_ad = "Google Ads" in e["caption"]
        if links and not _is_watch_url(first_url):
            continue
        if not links and not is_ad and _first_word(texts[0]) != watch_word:
            continue
        header = e["header"].strip()
        channel = links[1][1].strip() if len(links) > 1 else None
        ch_id = _channel_id(links[1][0]) if len(links) > 1 else None
        title = links[0][1].strip() if links else ""
        vid = _video_id(first_url)
        if channel is None:
            title = "(removed or private video)"
        product = "YouTube Music" if (header == "YouTube Music" or (first_url and "music.youtube.com" in first_url)) else "YouTube"
        watches.append(Watch(time=t, video_id=vid, title=title, channel=channel, channel_id=ch_id,
                             product=product, is_ad=is_ad))
    return watches, searches, bad_dates


# --------------------------------------------------------------------------- CSV

VIDEO_ID_RE = re.compile(r"^[\w-]{11}$")


def _message_text(raw: str) -> str:
    """Comment/chat text is stored as JSON fragments: {"text":"Hi "},{"text":"@Bob","mention":...}"""
    raw = (raw or "").strip()
    if raw.startswith("{"):
        try:
            parts = json.loads("[" + raw + "]")
            return "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
        except json.JSONDecodeError:
            pass
    return raw


def _col(header: List[str], *needles: str) -> Optional[int]:
    for i, h in enumerate(header):
        hl = h.strip().lower()
        if any(n in hl for n in needles):
            return i
    return None


def _cell(row: List[str], i: Optional[int]) -> str:
    return row[i].strip() if i is not None and i < len(row) else ""


def _parse_csv(name: str, raw: str, b: Bundle) -> bool:
    """Recognise one Takeout CSV by its columns and add its rows to the bundle."""
    rows = [r for r in csv.reader(io.StringIO(raw)) if any(c.strip() for c in r)]
    if len(rows) < 2:
        return False
    header, data = rows[0], rows[1:]
    hl = [h.strip().lower() for h in header]
    base = os.path.basename(name.replace("\\", "/").split(":")[-1])

    # subscriptions.csv: Channel ID, Channel URL, Channel title
    if all(len(r) >= 3 and CHANNEL_ID_RE.match(r[0].strip()) and "youtube.com/channel" in r[1] for r in data[:20]):
        b.subscriptions += [Subscription(r[0].strip(), r[2].strip()) for r in data
                            if len(r) >= 3 and CHANNEL_ID_RE.match(r[0].strip())]
        b.has_subscriptions_file = True
        return True

    # channel.csv: your own channel (Channel ID, Channel title, Channel visibility)
    if base.lower() == "channel.csv" or (len(hl) == 3 and "visib" in hl[2]):
        if data and CHANNEL_ID_RE.match(data[0][0].strip()) and len(data[0]) > 1:
            b.own_channel = data[0][1].strip()
            return True
        return False

    # comments.csv / live chats.csv
    text_i = _col(header, "comment text", "chat text")
    if text_i is not None:
        kind = "chat" if "chat" in hl[text_i] else "comment"
        time_i = _col(header, "timestamp")
        vid_i = next((i for i, h in enumerate(hl) if h == "video id"), None)
        for r in data:
            vid = _cell(r, vid_i)
            b.messages.append(Message(id=_cell(r, 0) or f"{base}:{len(b.messages)}",
                                      time=_parse_iso(_cell(r, time_i)),
                                      video_id=vid if VIDEO_ID_RE.match(vid) else None,
                                      text=_message_text(_cell(r, text_i)), kind=kind))
        return True

    # music library songs.csv
    song_i = _col(header, "song title")
    if song_i is not None:
        art_i = _col(header, "artist")
        b.library += [LibrarySong(_cell(r, 0), _cell(r, song_i), _cell(r, art_i)) for r in data if _cell(r, 0)]
        return True

    # Video metadata/videos.csv: videos you uploaded
    dur_i = _col(header, "duration (ms)")
    if dur_i is not None:
        title_i = _col(header, "video title")
        cat_i = _col(header, "category")
        priv_i = _col(header, "privacy")
        created_i = _col(header, "create timestamp")
        for r in data:
            try:
                ms = int(float(_cell(r, dur_i) or 0))
            except ValueError:
                ms = 0
            b.uploads.append(Upload(_cell(r, 0), _cell(r, title_i), _cell(r, cat_i), _cell(r, priv_i),
                                    _parse_iso(_cell(r, created_i)), ms // 1000))
        return True

    # "<playlist name> videos.csv": Video ID, Playlist video creation timestamp
    if len(header) == 2 and all(VIDEO_ID_RE.match(r[0].strip()) for r in data[:20] if r):
        pname = re.sub(r"(?i)[\s_-]*videos?$", "", os.path.splitext(base)[0]).strip() or base
        items = b.playlists.setdefault(pname, [])
        items += [PlaylistItem(r[0].strip(), _parse_iso(r[1].strip()) if len(r) > 1 else None) for r in data if r]
        return True
    return False


# --------------------------------------------------------------------------- public

def _dedupe_watches(ws: List[Watch]) -> List[Watch]:
    seen, out = set(), []
    for w in sorted(ws, key=lambda w: w.time):
        key = (int(w.time.timestamp()), w.video_id or w.title)
        if key in seen:
            continue
        seen.add(key)
        out.append(w)
    return out


def _dedupe_searches(ss: List[Search]) -> List[Search]:
    seen, out = set(), []
    for s in sorted(ss, key=lambda s: s.time):
        key = (int(s.time.timestamp()), s.query)
        if key not in seen:
            seen.add(key)
            out.append(s)
    return out


def _dedupe(items, key):
    seen, out = set(), []
    for it in items:
        k = key(it)
        if k not in seen:
            seen.add(k)
            out.append(it)
    return out


def load(paths: List[str], html_tz: Optional[tzinfo] = None) -> Bundle:
    """Load everything useful from the given Takeout paths."""
    html_tz = html_tz or datetime.now().astimezone().tzinfo or timezone.utc
    b = Bundle()
    json_watches, json_searches = [], []
    html_watches, html_searches = [], []
    html_sources, bad_dates = [], 0
    posts, plays = set(), set()

    for name, raw in _iter_files(paths):
        low = name.lower()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            continue
        if low.endswith(".json"):
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                continue
            if _looks_like_activity(data):
                w, s, p, g = _parse_activity_json(data)
                if w or s or p or g:
                    json_watches += w
                    json_searches += s
                    posts |= p
                    plays |= g
                    b.sources.append(name)
        elif low.endswith(".html"):
            if "content-cell" not in text or "youtube.com" not in text:
                continue
            w, s, bad = _parse_activity_html(text, html_tz)
            bad_dates += bad
            if w or s:
                html_watches += w
                html_searches += s
                html_sources.append(name)
        elif low.endswith(".csv"):
            try:
                if _parse_csv(name, text, b):
                    b.sources.append(name)
            except (csv.Error, IndexError) as e:
                b.warnings.append(f"Skipped {name}: {e}")

    # Prefer JSON (exact UTC timestamps, no language issues); use HTML only as a fallback.
    b.watches = json_watches if json_watches else html_watches
    b.searches = json_searches if json_searches else html_searches
    if (not json_watches and html_watches) or (not json_searches and html_searches):
        b.sources += html_sources
        if bad_dates:
            b.warnings.append(
                f"{bad_dates} HTML entries had a date format WatchLens could not read and were skipped. "
                "Re-export with the JSON format for full accuracy (see README).")
    elif not json_watches and not html_watches and bad_dates:
        b.warnings.append(
            "Found watch history in HTML but could not read its dates (probably a non-English export). "
            "Please re-export with the JSON format (see README).")

    b.watches = _dedupe_watches(b.watches)
    b.searches = _dedupe_searches(b.searches)
    b.subscriptions = list({s.channel_id: s for s in b.subscriptions}.values())
    b.messages = _dedupe(b.messages, lambda m: (m.kind, m.id))
    b.library = _dedupe(b.library, lambda x: x.video_id)
    b.uploads = _dedupe(b.uploads, lambda x: x.video_id)
    b.playlists = {k: _dedupe(v, lambda x: x.video_id) for k, v in b.playlists.items()}
    b.posts_viewed = len(posts)
    for _t, game in plays:
        b.playables[game] += 1
    return b

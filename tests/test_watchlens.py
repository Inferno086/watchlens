"""Run with:  python -m unittest discover tests"""

import json
import os
import re
import sys
import tempfile
import unittest
import zipfile
from datetime import timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

import make_sample  # noqa: E402
from watchlens.analyze import analyze  # noqa: E402
from watchlens.cli import main  # noqa: E402
from watchlens.enrich import parse_duration  # noqa: E402
from watchlens.loader import load  # noqa: E402
from watchlens.report import render  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))


class WatchLensTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.zip = os.path.join(cls.tmp, "takeout.zip")
        cls.watches, cls.searches = make_sample.write_zip(cls.zip, days=200)
        cls.bundle = load([cls.zip])
        cls.stats = analyze(cls.bundle, IST)

    def test_counts_and_dedupe(self):
        b = self.bundle
        self.assertEqual(len(b.watches), len(self.watches))      # My Activity duplicate removed
        self.assertEqual(len(b.searches), len(self.searches))
        o = self.stats["overview"]
        self.assertEqual(o["ads"], sum(1 for w in self.watches if w.get("ad")))
        self.assertEqual(o["music_plays"], sum(1 for w in self.watches if w.get("music")))
        self.assertEqual(o["removed"], sum(1 for w in self.watches if w["ch"] is None))
        self.assertEqual(len(b.subscriptions), 15)

    def test_extra_files(self):
        b, s = self.bundle, self.stats
        self.assertNotIn("My Test Channel", [x.title for x in b.subscriptions])   # own channel isn't a sub
        self.assertEqual(b.own_channel, "My Test Channel")
        self.assertEqual(b.posts_viewed, 20)
        self.assertEqual(dict(b.playables), {"Cosmic Farm": 10})
        self.assertEqual(s["comments"]["total"], 61)
        self.assertEqual(s["chats"]["total"], 30)
        self.assertEqual(s["comments"]["first"]["text"], "my first ever comment")
        first = [m for m in b.messages if m.id.endswith("0" * 20)][0]
        self.assertEqual(first.text, "Great video @Someone thanks!")
        wl = s["playlists"]["watch_later"]
        self.assertGreaterEqual(wl["saved"], 30)  # repeats of the same video count once
        self.assertIsNotNone(wl["oldest_waiting"])
        self.assertGreater(wl["watched"], 0)
        self.assertEqual(s["library"]["songs"], 20)
        self.assertEqual(s["uploads"]["count"], 2)
        html = render(s)
        for sid in ("talk", "playlists", "more-activity"):
            self.assertIn(f'id="{sid}"', html)

    def test_on_repeat_and_daily(self):
        s = self.stats
        rep = s["on_repeat"]
        self.assertTrue(rep["videos"] and rep["music"])
        self.assertTrue(all(r["times"] >= 2 for r in rep["videos"] + rep["music"]))
        self.assertTrue(all(r["channel"].endswith(" - Topic") for r in rep["music"]))
        self.assertFalse(any(r["channel"].endswith(" - Topic") for r in rep["videos"]))
        n_daily = sum(len(v) for v in s["daily"]["days"].values())
        self.assertEqual(n_daily, s["overview"]["videos"] + s["overview"]["music_plays"])
        self.assertIn('id="days"', render(s))
        self.assertNotIn("daily", analyze(self.bundle, IST, include_daily=False))

    def test_daily_data_cannot_break_out_of_script(self):
        b = load([self.zip])
        b.watches[5].title = "evil </script><script>alert(1)</script>"
        html = render(analyze(b, IST))
        start = html.index('id="d-data">')
        end = html.index("</script>", start)
        self.assertIn("evil \\u003c/script>", html[start:end])
        self.assertNotIn("<", html[start + len('id="d-data">'):end])

    def test_non_video_entries_not_removed(self):
        # posts, surveys and playables must not show up as "removed videos"
        self.assertEqual(self.stats["overview"]["removed"], sum(1 for w in self.watches if w["ch"] is None))

    def test_zip_next_to_folder_read_once(self):
        d = os.path.join(self.tmp, "parent")
        os.makedirs(d, exist_ok=True)
        z = os.path.join(d, "takeout-test.zip")
        with open(self.zip, "rb") as src, open(z, "wb") as dst:
            dst.write(src.read())
        with zipfile.ZipFile(z) as zf:
            zf.extractall(os.path.join(d, "takeout-test"))
        b = load([d])
        self.assertEqual(len(b.messages), len(self.bundle.messages))
        self.assertEqual(b.posts_viewed, self.bundle.posts_viewed)
        from watchlens.cli import find_takeout
        self.assertEqual(find_takeout(d), [os.path.join(d, "takeout-test")])

    def test_titles_stripped(self):
        titles = {w.title for w in self.bundle.watches}
        self.assertFalse(any(t.startswith("Watched ") for t in titles))

    def test_html_matches_json(self):
        for style in ("us", "in"):
            path = os.path.join(self.tmp, f"watch-history-{style}.html")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(make_sample.to_html(self.watches, style))
            b = load([path], html_tz=IST)
            self.assertEqual(len(b.watches), len(self.watches), style)
            s = analyze(b, IST)
            self.assertEqual(s["by_hour"], self.stats["by_hour"], style)
            self.assertEqual(s["top_channels"][0]["channel"], self.stats["top_channels"][0]["channel"])
            self.assertEqual(s["overview"]["ads"], self.stats["overview"]["ads"])

    def test_other_languages(self):
        # Spanish-style prefix and Japanese-style suffix
        for pre, suf in (("Has visto ", ""), ("", " を視聴しました")):
            wj, _ = make_sample.to_json(self.watches[:300], [])
            for e in wj:
                if e.get("subtitles"):
                    e["title"] = pre + e["title"][len("Watched "):] + suf
            path = os.path.join(self.tmp, "historial.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(wj, fh, ensure_ascii=False)
            b = load([path])
            originals = {w["title"] for w in self.watches[:300] if w["ch"]}
            self.assertTrue({w.title for w in b.watches if not w.removed} <= originals, (pre, suf))

    def test_folder_input(self):
        d = os.path.join(self.tmp, "unzipped")
        with zipfile.ZipFile(self.zip) as z:
            z.extractall(d)
        self.assertEqual(len(load([d]).watches), len(self.watches))

    def test_durations_cap_estimate(self):
        durs = {w.video_id: 60 for w in self.bundle.watches if w.video_id}
        s = analyze(self.bundle, IST, durations=durs)
        self.assertLessEqual(s["overview"]["est_hours_videos"], self.stats["overview"]["est_hours_videos"])
        self.assertIn("durations", s)

    def test_parse_duration(self):
        self.assertEqual(parse_duration("PT1H2M3S"), 3723)
        self.assertEqual(parse_duration("PT45S"), 45)
        self.assertEqual(parse_duration("P1DT1M"), 86460)
        self.assertEqual(parse_duration("P0D"), 0)

    def test_report_is_offline(self):
        html = render(self.stats)
        self.assertIn("Built with Claude", html)
        self.assertIn("default-src 'none'", html)
        self.assertIsNone(re.search(r'<(script|img|link|iframe)[^>]+(src|href)="http', html))

    def test_empty_input(self):
        path = os.path.join(self.tmp, "empty.json")
        with open(path, "w") as fh:
            fh.write("[]")
        s = analyze(load([path]), IST)
        self.assertTrue(s.get("empty"))
        self.assertIn("No watch history", render(s))

    def test_cli_default_output_next_to_export(self):
        rc = main([self.zip, "--no-open"])
        self.assertEqual(rc, 0)
        self.assertTrue(os.path.exists(os.path.join(os.path.dirname(self.zip), "watchlens-report.html")))

    def test_cli_year_filter(self):
        out = os.path.join(self.tmp, "r.html")
        js = os.path.join(self.tmp, "s.json")
        rc = main([self.zip, "-o", out, "--json", js, "--no-open", "--tz", "Asia/Kolkata", "--year", "2023"])
        self.assertEqual(rc, 0)
        with open(js, encoding="utf-8") as fh:
            s = json.load(fh)
        self.assertTrue(s["overview"]["first"].startswith("2023"))
        self.assertTrue(s["overview"]["last"].startswith("2023"))


if __name__ == "__main__":
    unittest.main()

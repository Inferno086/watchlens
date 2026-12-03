# WatchLens

**Turn your YouTube history into a private, good-looking report. It runs on your own computer, offline.**

You download your data from Google Takeout and run one command. You get a single web page that shows things like:

- your most-watched channels, by **number of videos** and by **estimated hours**
- how much time you've spent on YouTube in total and each year
- **when** you watch: hour of day, day of week, and a week-at-a-glance heatmap
- your busiest day, biggest binge, longest daily streak and night-owl score
- **On repeat:** your most rewatched videos and most replayed songs, as two top-25 lists
- **Day by day:** a clickable calendar (plus a date picker) that lists every video you watched on any date, with times
- the first video in your history, your longest-running favourite channel and your newest obsession
- what you search for (top searches and top words)
- YouTube Music: top artists and songs
- subscriptions: channels you watch a lot but aren't subscribed to, and subscriptions you never watch
- **comments and live-chat messages** you've written: per year, your very first one, and where you commented most
- **Watch later honesty check:** what share of saved videos you actually watched, and the video waiting longest
- your playlists, your YouTube Music library, your own channel's uploads, community posts you opened, and Playables games
- *optional:* **categories** (Gaming, Education, Music...) and **video-length** stats, if you add a free YouTube API key

![Report overview](docs/screenshot-overview.png)

<p align="center"><img src="docs/screenshot-habits.png" width="66%" alt="When you watch"> <img src="docs/screenshot-mobile.png" width="26%" alt="Mobile, dark mode"></p>

<p align="center"><img src="docs/screenshot-days.png" width="80%" alt="Day by day calendar"></p>

*The screenshots use made-up data. Open [`examples/sample-report.html`](examples/sample-report.html) in your browser to try a full sample report.*

> **Built with Claude.** The code was written with Claude, Anthropic's AI assistant. That alone doesn't make it trustworthy, so the next section explains how you can check it yourself.

---

## Privacy: why you can trust it (and how to check)

Your watch history is personal, so WatchLens is built to keep it on your machine:

| | |
|---|---|
| **Runs offline** | Reading and analysing your data needs no internet. Nothing is uploaded. |
| **No dependencies** | It uses only Python's standard library, so there are no third-party packages that could hide anything. |
| **Small and readable** | About 1,500 lines of plain Python in [`watchlens/`](watchlens). |
| **The report can't phone home** | The HTML file has a Content-Security-Policy that blocks every network request. It loads no fonts, images, scripts or trackers from anywhere. |
| **Network code is in one place** | The only file that touches the internet is [`watchlens/enrich.py`](watchlens/enrich.py). It runs only if *you* pass `--api-key`, and then it sends nothing but public video IDs to Google's official YouTube API. |

Check it yourself:

```bash
# The only network code should be in enrich.py
grep -rn "import urllib\|http.client\|import socket\|import requests" watchlens/
```

This should only find `enrich.py`. (`loader.py` uses `urllib.parse`, but only to read video IDs out of links. It never connects to anything.)

Or turn off your Wi-Fi and run it. It works the same.

⚠️ **The report you generate contains your viewing history**, including a full day-by-day list of what you watched (use `--no-daily` to leave that out). Treat it like a private document. Don't upload it publicly by accident, and don't commit your Takeout files to Git. The included `.gitignore` already blocks the usual file names.

WatchLens is an independent open-source project. It is not affiliated with YouTube, Google or Anthropic.

---

## Quick start

Put your Takeout export (the zip, or the unzipped `takeout-...` folder) **next to** the `watchlens` folder, open a terminal inside `watchlens`, and run:

```bash
python -m watchlens          # Windows: py -m watchlens
```

WatchLens finds the export by itself, and the report opens in your browser. If you're new to this, follow the steps below.

---

## Step-by-step guide

### Step 1: Export your YouTube data from Google Takeout

1. Go to **<https://takeout.google.com>** and sign in to the account you watch YouTube with.
2. Near the top, click **Deselect all**.
3. Scroll down to **YouTube and YouTube Music** and tick it.
4. Under it, click **Multiple formats**. Find **history** and change it from *HTML* to **JSON**, then click OK.
   *(HTML works too, but JSON is more accurate and works in every language.)*
5. Click **All YouTube data included**. Leave everything ticked (history, subscriptions, comments, live chats,
   playlists, music library...), because WatchLens uses all of it. Only untick **videos**: those are your own uploaded
   video files, which can make the download huge, and WatchLens doesn't need them.
6. Click **Next step** at the bottom.
7. Choose **Export once**, file type **.zip**, and any size. Click **Create export**.
8. Wait for Google's email. It can take a few minutes or a few hours. Download the zip. *(The link expires after about a week.)*

You don't need to unzip it. WatchLens reads the zip directly. Unzipped folders work too.

> Tip: if you've cleared or paused your watch or search history, that part is gone for good and won't be in the export.

### Step 2: Install Python (if you don't have it)

You need **Python 3.9 or newer**. Check by opening a terminal and typing:

```bash
python --version      # or: python3 --version   (Windows: py --version)
```

If you don't have it:

- **Windows:** download it from <https://www.python.org/downloads/>. In the installer, **tick "Add python.exe to PATH"**.
- **macOS:** download it from <https://www.python.org/downloads/> or run `brew install python`.
- **Linux:** it's usually already installed. If not: `sudo apt install python3`.

How to open a terminal: on **Windows**, press Start, type `cmd`, and press Enter. On **macOS**, press Cmd+Space, type `Terminal`, and press Enter.

### Step 3: Download WatchLens

**Option A, no Git needed:** on this GitHub page, click the green **Code** button, then **Download ZIP**, and unzip it somewhere (for example, Desktop).

**Option B, with Git:**

```bash
git clone https://github.com/<your-username>/watchlens.git
```

### Step 4: Put the export in the right place

The easiest setup is to put the export **next to** the WatchLens folder (the folder that contains `README.md`):

```
Desktop/
├── takeout-20260101T120000Z-1-001.zip      ← your export (zip, unzipped folder, or both)
├── takeout-20260101T120000Z-1-001/
└── watchlens/                              ← this project (README.md, watchlens/, tests/ ...)
```

It can also go *inside* the WatchLens folder. Your export's file names are already in `.gitignore`, so Git won't pick them up. If you have both the zip and the unzipped folder, WatchLens reads only the folder, so nothing is counted twice.

### Step 5: Run it

**Option A: Terminal (Command Prompt / Terminal app)**

Go into the WatchLens folder and run it:

```bash
cd Desktop/watchlens          # the folder that contains README.md
python -m watchlens           # Windows: py -m watchlens
```

With no path, WatchLens looks for a `takeout-...` folder or zip in the current folder and in the folder above it. You can also give the path yourself:

```bash
python -m watchlens ~/Downloads/takeout-20261203T140000Z-001.zip
```

- On **Windows**, use `py` instead of `python` if `python` doesn't work.
- **Tip:** type `python -m watchlens ` (with a space at the end), then **drag the zip or folder into the terminal window** to paste its path.
- If Google split your export into several zips, pass all of them: `python -m watchlens takeout-001.zip takeout-002.zip`

**Option B: VS Code**

1. In VS Code: **File → Open Folder...** and choose the WatchLens folder (the one with `README.md`).
2. Open a terminal inside VS Code: **Terminal → New Terminal** (or press Ctrl+\`). It already starts in the right folder.
3. Type `py -m watchlens` (Windows) or `python -m watchlens` (macOS/Linux) and press Enter.

Don't use the ▶ "Run Python File" button on a single file. WatchLens is a package, so it has to be started with `-m watchlens` as shown above.

You'll see something like:

```
WatchLens 1.2.1 · Built with Claude · runs offline on your computer
  found C:\Users\you\Desktop\takeout-20260101T120000Z-1-001
  read Takeout\YouTube and YouTube Music\history\watch-history.json
  read Takeout\YouTube and YouTube Music\comments\comments.csv
  read Takeout\YouTube and YouTube Music\subscriptions\subscriptions.csv
  ...
  41,250 watch entries, 5,310 searches, 212 subscriptions

Report saved to C:\Users\you\Desktop\watchlens-report.html
```

The report opens in your browser automatically. It's saved **next to your Takeout export** (not inside the WatchLens folder), so your personal report never ends up in the project or on GitHub. It's a single file, so you can keep it, open it on your phone or print it to PDF.

---

## Options

| Option | What it does |
|---|---|
| `-o FILE` | Where to save the report (default: `watchlens-report.html` next to your Takeout export) |
| `--year 2025` | Make a report for a single year, "Wrapped"-style |
| `--since 2024-01-01` / `--until 2024-06-30` | Only include a date range |
| `--tz Asia/Kolkata` | Time zone for the hour and day charts (default: your computer's). Useful if you travelled or moved. |
| `--top 50` | How many channels to list (default 25) |
| `--title "My YouTube"` | Custom report title |
| `--json stats.json` | Also save every number as JSON, for your own analysis |
| `--api-key KEY` | Add categories and video lengths (see below) |
| `--region IN` | Language/region for category names when using `--api-key` |
| `--no-daily` | Leave out the day-by-day calendar (a smaller report, nicer to share) |
| `--no-open` | Don't open the browser automatically |

Examples:

```bash
python -m watchlens takeout.zip --year 2025 -o youtube-2025.html
python -m watchlens takeout.zip --tz Europe/London --top 50 --json stats.json
```

---

## Optional: categories and exact video lengths

Google's export doesn't say how long each video is or what category it belongs to. With a **free YouTube Data API key**, WatchLens can look this up. You then get:

- a **category breakdown** (Gaming, Education, Music, Science & Technology...)
- a **video-length** chart (how many Shorts-length vs. long videos you open)
- **more accurate watch-time** numbers
- **titles** for old videos you commented on or saved, which aren't in your watch history

How to get a key (about 5 minutes):

1. Go to <https://console.cloud.google.com/> and sign in.
2. Create a project: click the project picker at the top, then **New project**. Give it any name.
3. Open **APIs & Services → Library**, search for **YouTube Data API v3**, and click **Enable**.
4. Open **APIs & Services → Credentials → Create credentials → API key**. Copy the key.
5. *(Recommended)* Click the key, then under **API restrictions** choose **Restrict key** and select only **YouTube Data API v3**.

Then run:

```bash
python -m watchlens takeout.zip --api-key YOUR_KEY
```

Or set it once as an environment variable so it never appears in your shell history:

```bash
export YOUTUBE_API_KEY=YOUR_KEY        # macOS / Linux
set YOUTUBE_API_KEY=YOUR_KEY           # Windows (cmd)
python -m watchlens takeout.zip
```

Good to know:

- **It's free.** Each request looks up 50 videos and costs 1 unit of the 10,000 free daily units, so even 100,000 videos uses only about 2,000.
- **What's sent:** only video IDs, which are public. Google already has your history, so nothing new is revealed.
- Results are cached in `watchlens-cache.json` (next to your export), so later runs don't ask again.
- **Never share your API key** or commit it to Git.
- Deleted or private videos can't be looked up. The report shows what percentage of videos had a known length.

---

## How the numbers are calculated

- **Watch time is an estimate.** Google records *when* you opened a video, not how long you watched it. WatchLens counts the time until you opened the next video. If more than 30 minutes passed, it treats that as a break, and the last video before the break gets your typical per-video time. With an API key, each estimate is also capped at the video's real length, which makes it much more accurate. Autoplay and videos left running in a background tab can still inflate the numbers.
- **A session** is a run of videos with no gap longer than 30 minutes. Your "biggest binge" is the session with the most videos.
- **Ads** that show up in your history are counted separately and left out of everything else.
- **Removed or private videos** count in your totals but not in channel stats, because their channel is no longer known.
- **YouTube Music** plays are shown in their own section and not mixed into the video stats.
- **On repeat → Music** counts YouTube Music plays plus regular-YouTube plays from artist "- Topic" and VEVO channels (and, with an API key, any video in the Music category). Everything else goes in **On repeat → Videos**.
- **Times** in the JSON export are exact UTC timestamps. WatchLens converts them to your time zone, correctly handling daylight saving.
- If you tick both *YouTube* and *My Activity* in Takeout, the same events appear twice. WatchLens removes the duplicates.
- **Comments, live chats, playlists and the music library** come from their own files and are *all-time*. They often go back years before your watch history starts.
- **Watch later check:** a saved video counts as watched if it appears in your history *after* you saved it. Only videos saved while your history was being recorded are counted, so the result is fair.
- Non-video entries in your history (community posts, surveys, Playables games) are counted separately and never as "removed videos".

---

## Troubleshooting

**Why don't my hours match YouTube Recap?**
YouTube measures real playback time internally, but Google doesn't include it in Takeout. WatchLens can only estimate it from when you opened each video. An API key makes the estimate a lot closer (see above).

**There's no "What you search for" section**
Your export had no `search-history` file. Search history is often paused, or "history" wasn't fully ticked in Takeout. You can check at <https://myactivity.google.com/product/youtube>.

**"No YouTube watch or search history found"**
Make sure you ticked *YouTube and YouTube Music* and that **history** was included (Step 1, point 5). If your YouTube watch history was paused, Google has nothing to export.

**My export is in another language / HTML dates can't be read**
JSON works in every language. HTML dates are read only in common English formats. Re-export with **history → JSON** (Step 1, point 4).

**The hours look shifted**
Pass your time zone explicitly, for example `--tz Asia/Kolkata`. On **Windows**, named time zones may first need `pip install tzdata`.

**`python` is not recognised (Windows)**
Use `py -m watchlens ...`, or reinstall Python with "Add python.exe to PATH" ticked.

**The export is huge**
WatchLens skips your uploaded videos and other files automatically. For a smaller download, untick **videos** in Takeout.

---

## Install as a command (optional)

```bash
pip install .
watchlens takeout.zip
```

## Try it with fake data / run the tests

```bash
python tests/make_sample.py sample-takeout.zip       # creates a made-up export
python -m watchlens sample-takeout.zip
python -m unittest discover tests
```

The tests cover JSON and HTML exports, comments/chats/playlists/library/uploads CSVs, English (US and India date styles), other languages, duplicate removal, ads, removed videos, folder and zip input, and checking that the report makes no network requests.

## Project layout

```
watchlens/
  loader.py    finds and parses Takeout files (zip, folder, JSON, HTML, CSV: history,
               subscriptions, comments, live chats, playlists, music library, uploads)
  analyze.py   turns records into statistics
  enrich.py    optional YouTube API lookups (the only network code)
  report.py    builds the HTML report
  charts.py    small SVG chart helpers
  cli.py       command-line options
tests/         unit tests and a fake-data generator
examples/      a sample report made from fake data
```

## Contributing

Issues and pull requests are welcome. Some ideas:

- read more HTML date formats and languages
- titles for old videos in the comments section without needing an API key
- comparing two years side by side

Please keep the core rules: **standard library only, and nothing leaves the user's computer unless they opt in.**

## License

MIT. See [LICENSE](LICENSE).

---

<p align="center"><b>Built with Claude</b> · not affiliated with YouTube, Google or Anthropic</p>

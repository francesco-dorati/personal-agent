# Personal Agent: the app

An app for your personal-agent workspace: your habits, profile, people and work,
read from your own personal-agent MCP server. Built with [Reflex](https://reflex.dev)
(Python, compiled to a web page) and shown in its own Mac window.

This branch (`app`) holds only the app. The server is on `main`; the earlier
terminal version is on `tui`.

## What's in it so far

- **Home**: a greeting, where your data comes from, what has moved over.
- **Tracking**: from your Habits, Habits Log and Daily Check-In (plus Journaling,
  Interactions and Movies for the day panel). At the top, one day: today, or any day
  clicked in the calendar or reached with ← →. It shows the habits logged that day, with how long
  they lasted (Minutes, from the watch or typed in Notion) and their note (click
  one to edit its note and minutes, and for the Health habits when it started, the distance, the heart rate and the
  calories, or to remove it; "Log habit" adds one for that day), whether the day is logged (a
  checkbox, ticked by itself when you log a habit: on a logged day, what isn't there wasn't done; needs the
  server's `set_logged`), how work and life went (one tap each, Bad to Great, both optional, saved at once as
  Work Satisfaction and Satisfaction, 20 to 100), a note if you want one, and the night's sleep (from an Apple Watch, see the server's
  docs/apple-watch.md, or added by hand), and what Notion holds for that date: journal
  entries, interactions and who was there, films watched. In the calendar the
  logged days carry a small dot: a dark square with a dot is a logged day with nothing on it.
  The history begins on 1 December 2025 (`START` in `habits_data.py`): older logs stay in Notion, unread. The calendar's squares keep
  one size: a long history scrolls sideways and opens on the newest weeks. Each
  habit shows its Notion page icon in its colour (its category's icon, from Habit Categories, when it
  has none; the category filters show those icons too); the cards are ordered by category. Each habit is a
  card: tick it when done today (it's written to your Habits Log at once, as when
  you tell the assistant), or click it and the page turns to it: the other cards go grey,
  the calendar shows only that habit, and under the cards come its numbers, every week
  against the target, and which days and times (click it again, "All habits" or Esc to go
  back). With no habit selected, the charts under the cards are: week by week (days logged,
  by category), targets met each week, momentum (each habit's last 4 weeks against the 4
  before), best days and time of day. Each card also shows the last 14 days: click a day to log it
  or, if it's logged, to remove it (it asks first; a removed log goes to Notion's trash,
  where it can be restored for 30 days). Removing needs the server's `unlog_habit`. Hints worked
  out from the logs (habits that went quiet together and whether that happened
  before, your anchor habit, limits, your steadiest habit), a calendar of every
  day, each habit's last 12 weeks and state, your best weekdays, and how your
  check-ins compare on anchor days. Invented sample data until yours is fetched.
- **To review**: what the assistant proposed (your Assistant Queue), grouped by the
  conversation it came from, with the reason. Each change shows its properties (old →
  new for updates), its page text, and any warning from the server (an edit in the row
  that can't be used, a similar item that already exists). Approve writes it to Notion
  at once (approve, then apply); Decline writes nothing and takes an optional reason.
  "Approve all" / "Decline all" for a batch; a change that closes something or moves a
  date asks for an explicit yes. To change a proposal first, use "Edit in Notion": the
  preview then shows your version. Below: what was applied lately. A change opens as its whole page: new lines in green,
  changed ones in yellow (point at them, or tap, to see what they said), removed ones in red.
- **Activities**: Movies and Books side by side, one line of posters and covers each (it scrolls
  sideways; click the card for its page, a picture for that film or book). Under them the
  hobbies you're active in, each with the last 12 weeks of the habit it's linked to (brighter:
  more days; hover one for its dates), that habit's name, how long since the last time and how
  often in 30 days; click it for the habit.
  Then "Want to try" and "Paused", as short lists.
  "Experiences" (the Experiences database): trips, concerts, dinners. "Log one" (and Edit) saves
  at once; a country or city you don't have yet is added, and names found in People are linked. Open one
  to see what else you have from those days: journal, people met and films. A trip can have
  several cities and countries (with commas); a part you want to remember on its own is another
  experience with its own dates, and shows inside the longer one. The type
  "Living" is for longer stays (an Erasmus, an internship): it shows what you did in that time,
  and marks the place as lived in.
  Covers and posters load from the app's own copies (`pics.py`, in
  `~/.cache/personal-agent-app/pics/`), fetched once from Open Library, Google Books and TMDB.
- **Four tiles on Tracking** choose what's under the day, and show the chosen day too: **Habits** (the calendar,
  every habit, the habits' own charts; the tile counts those behind), **Sleep** (the night, two weeks of nights, every
  night as a calendar, and what the nights say on their own), **Screen time** (`screen_data.py`; only once an iPhone
  sends it, see the server's docs/screen-time.md: the day by category and app, today's from tomorrow morning, two weeks, the most used apps; tap an
  app's category to change it, which needs the server's `set_app_category`) and **Analysis** (`cross_data.py`): different sides of your
  life together. The last four weeks day by day (where you were, screen time, sleep, kind of day, every habit; tap a day
  to open it), the days with the least and the most screen time and what was in them, its average by place and by kind of
  day, and the habits that go with more or less of it (against days in the same place, and only when chance is unlikely).
  The year side by side, a column a week (where you were, each kind of habit, films, meetings, sleep,
  energy, life; tap a week to read it); what comes together or never does on the same day and the day after; days a week
  of everything in each place you logged for two weeks; the night after each habit; the day after a longer night; what
  good days have in common, once enough are rated. A link is shown only if days compared within the same month make chance
  unlikely (about 1 in 100), with at least 8 logged days on each side; nights need 5 on each side. A habit logged before
  6:00 counts for the evening that was ending. `/habits/sleep` and `/habits/analysis` open those two directly.
- **On track, Slipping, Quiet**: on track when the target is met or it's still in time by the habit's own rhythm (a
  weekly habit up to 11 days after the last one, a daily one up to 2); slipping past that, or under half of the target in the
  last 4 weeks; quiet when it's been over three times its rhythm, and at least two weeks.
- **A day not marked as logged is unknown, not missed**: percentages, targets, "quiet" and averages count only the days
  marked as logged (or with a log of that habit), and a streak goes over up to 3 such days in a row.
- **Where you were**: the pill next to the day on Tracking. You only say it when it changes, and it's
  saved in that day's check-in (City). Said for today, the days after keep it until the next
  change (Still There); said for a past day, it's that day only, unless you pick a last day (City
  Until) or "From then on". It wins over trips and longer stays in Experiences, which
  fill the days you don't set. The Places card shows where you are now.
- **What kind of day it was**: the pill beside it (Work, Uni, Study, Planning, Vacation, Free; more than one is fine), saved
  at once in that day's check-in (Day type, a multi-select with those options). Saying it marks the day as logged.
  "Day type", after the habit filters, colours the calendar by it and counts the days of each; two kinds share a square.
- **Places** (the card with flags on Activities): the Countries and Cities databases in one view, by
  Lived, Visited, Would live there and the rest. The heart is whether you liked it, the house
  whether you'd live there. Open a place to change it: one tap saves (tap again to clear), notes
  save when you leave them, cities are added right there, and the icons at the top rename it or
  remove it (to Notion's trash, 30 days). "Would live there" is Would Live on a city and Appeal on
  a country. A country's organizations and opportunities are under "Work". New countries get
  their region and flag by themselves (`countries.py`).
- **Books** (Activities → Books): what you're reading now with how far you are (page, percent,
  which day), your shelves as covers (Want to read, Finished, Abandoned), numbers (finished this
  year, pages read, pages on average, days to finish a book) and charts by year, verdict,
  category, language and subject. A book's window takes the page you reached, its status and
  verdict, and, for a book without one, its ISBN: typed, scanned from the barcode with the
  camera ("Scan barcode", or "From a photo"), or picked from its editions ("Find editions").
  The ISBN brings the cover, year, pages, subjects and language from Open Library, SBN (the Italian
  libraries) or Google Books. "Add a book"
  looks an ISBN up and shows the book before adding it. These are your own changes: Save writes
  them at once (through the Assistant Queue, approved by your click). "Fill details" sends the
  details that books with an ISBN lack to To review instead. Ticking your reading habit (Read
  Book…) asks which book and which page. "What to read next" (the server's `book_suggestions`):
  your Want to read shelf, more by the authors you rated highest, and well-loved books in the
  subjects of the books you liked. The barcode scanner is ZXing (Apache-2.0, assets/vendor).
- **Movies** (Activities → See all): every film as a poster, latest first, with your average,
  hours watched, average length, films this month and rewatches; charts by month, by your
  rating, genre and decade, and your directors. Click a poster for the film's window: its
  details, when you watched it (first watch or rewatch), your comment and the notes on its
  Notion page. "Sync Letterboxd" (and, quietly, every
  refresh, at most hourly) writes your latest diary entries to Movies at once, with a habit log
  for a first watch; only uncertain matches (a similar title, another year) wait in To review.
  "Import whole diary" takes Letterboxd's data export (Settings → Data → Export) for everything
  before; that one proposes, in To review. "Your watchlist", at the
  bottom (from the server's `movie_watchlist`): your Letterboxd watchlist as of the last export
  you imported, without the films you've seen, filtered by genre. The app doesn't recommend
  films: ask the assistant. "All films" shows the
  first rows, with Show all. The server needs `LETTERBOXD_USER` in its .env; with `TMDB_API_KEY` too, the
  films come with year, director, country, runtime, genres, language and poster, and the
  Movies list shows the poster and "year · director · runtime".
- **Opportunities**: what to do in the next 30 days, then your applications by month and stage, the
  people who could help, and the organizations. Each application is a card with its date and what's
  still missing, and has a page of its own: its Notion page in the same sections for every
  application (what it is, why, dates, requirements, documents, admission, people to contact, money,
  to find out, links, notes, and your own), tasks, who could help and how it went there before.
  Click a line to change it, tick it, add one at the end of its list, or edit a section as text;
  it's written to Notion as you go, with Undo. `@Name` links a person, an organization or another
  application: it opens in the app, and in Notion it's a link to their page. A name you don't have
  yet can be added to People from there. In Dates, a line like `Round 2: 12 Jan 2027` puts
  that round in the calendar, each on its own. A page written another way is shown sorted into the same
  sections, and sorted in Notion at your first change (`page_text.py` holds the structure). Modify
  changes the details. Move one along, give it your own day (the Apply By
  property), add its tasks, or add a new one.
- **Direction**: what you're doing now and what could come next on one line of time, the decisions
  between them (and the ones that wait on each other), and the goals that need a look.
- **Areas, Work**: templates for now (`blueprint.py` says which blocks go on each,
  `pages/template.py` draws them). Every area shares one frame (how it's going, next steps,
  goals, history, people) with a slot of its own graphs that depends on the kind of area; Work is
  the current job, the same idea with much more detail.
- **About me** (from Direction): who you are, your four directions, what matters (priorities by
  group and time horizon), limits on a 12-month timeline, preferences, and how
  the assistant should behave; each card opens its own page.
- **Connection** (the status line at the bottom of the sidebar): whether the
  server answers, what was fetched, and where the settings live.
- The other tabs say what they will show; they move over one at a time.

## Keyboard

| Keys | |
|---|---|
| ⌘1 … ⌘8 | the tabs, in sidebar order (Ctrl outside the Mac app) |
| ⌘9 | Connection |
| ⌘R / ⇧⌘R | refresh your data / reload the page |
| Esc, ⌘[ | back |
| ? | the list of shortcuts |

Hold ⌘ to see each tab's key in the sidebar.

## Set up

```sh
git clone -b app <this repo> personal-agent-app
cd personal-agent-app
cp .env.example .env        # then fill in the server address and token
uv sync
```

`.env` is git-ignored. It needs:

- `PA_SERVER_URL`: your server's address ending in `/mcp`
- `PA_SERVER_TOKEN`: the server's `PERSONAL_AGENT_TOKEN`

The server's own names (`PERSONAL_AGENT_PUBLIC_URL`, `PERSONAL_AGENT_TOKEN`) work too.
The server needs its `data` tool (on `main` since "Add `data` tool").

## Run it

**As a Mac app** (own window and Dock icon):

```sh
zsh macos/make-app.sh
```

This builds "Personal Agent" in `~/Applications`, replacing the terminal
version's app (the terminal version itself stays on the `tui` branch). The first run builds
the page and downloads its packages, so it takes a few minutes; after that the
app opens in about five seconds. Re-run it after pulling changes.

View > Phone Preview (⇧⌘P) gives the window a phone's size, so the page shows its phone
layout; again, and it's back as it was.

**On your phone (iPhone or Android), from a machine that stays on:**

```sh
git clone -b app <this repo> personal-agent-app && cd personal-agent-app
bash jetson/install.sh      # again after every git pull; --remove takes it off
```

It runs the app as a service beside the personal-agent server (taking the server's token from
`~/personal-agent/.env`) and prints its address, `https://<machine>.<tailnet>.ts.net:8443`.
With Tailscale on, open it on the phone, then: iPhone, Safari > Share > Add to Home Screen;
Android, Chrome > ⋮ > Add to Home screen > Install.

The app has no login, so this address must stay private: it uses Tailscale **Serve** (your own
devices only), never Funnel (the public internet). The script refuses a port that is on Funnel,
and the app itself refuses any request that came through it (`personal_agent_app/guard.py`).

**In a browser, while working on it:**

```sh
uv run reflex run           # http://localhost:3000, reloads on every save
```

The app only listens on the computer it runs on (127.0.0.1), never on your network.
What it fetched last is saved in `~/.cache/personal-agent-app/`, so it opens
with your data even when the server can't be reached.

## Layout

```
rxconfig.py                  Reflex settings (theme, this computer only)
assets/theme.css             the warm dark gray on top of Radix Themes
assets/keys.js               keyboard shortcuts
assets/manifest.json, icons/ the home screen app (phone)
jetson/install.sh            runs the app on the Jetson, for your phone
personal_agent_app/
  personal_agent_app.py      the pages and their addresses
  layout.py                  sidebar, the phone's bottom bar, page frame, cards
  state.py                   status, refresh, connection check
  live.py                    settings, saved data, talking to the server
  theme.py                   colours and tabs
  habits_data.py             the habit analysis (pure Python, tested)
  review_data.py             To review: the Assistant Queue, ready to show (tested)
  screen_data.py             Screen time: days, categories, what goes with it (tested)
  hobbies_data.py            Hobbies, Books and Movies, ready to show (tested)
  about_data.py              About me: profile and direction pages, priorities, limits
  sample.py                  invented data for every tab, in the server's format
  launch.py                  what the Mac app runs
  pages/                     home, habits, review, hobbies, about, connection, templates
tests/                       python -m unittest discover tests
macos/                       the Mac window (Swift), its build script, the icon
                             (make_logo.py draws it; icon-pixel.png is the original)
```

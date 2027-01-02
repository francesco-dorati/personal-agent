# Changelog

Structure and behaviour changes that existing users need to apply.

## Unreleased

- Optional, for the Supervisors view of the app's Opportunities page: a database **Supervisors** (Status: FOUND, TO-CONTACT, CONTACTED,
  NO-REPLY, REPLIED, DECLINED; Match: HIGH, MEDIUM, LOW; Difficulty: EASY, MEDIUM, HARD; Takes MPhils: YES, ASK, NO; Priority: FIRST,
  SECOND, BACKUP; Department, Lab, Works On, Why, Openings, Notes, E-Mail: text; Website: URL; Last Contact: date;
  Organization, Opportunities, Person: relations, the last one to People; for the students of a professor, in the same
  database: Student Of, a relation to Supervisors itself, and Role: text). Run `overview(refresh=true)` after adding it.
- Optional, for the Papers view there: a database **Papers** (Supervisor: relation to Supervisors, called Papers on the other side; Link: URL;
  In Simple Words, Daily Work, My Reaction: text; Direction: UNDERSTAND, WORLD-MODELS, ROBOT-LEARNING, FEEDBACK, REASONING; Cool, Would Do It:
  numbers from 1 to 5), and in Supervisors a rollup **Would Do It**, the average of theirs. Run `overview(refresh=true)` after adding it.
- New tool for apps: `remove_item`, when the user deletes a supervisor, a person, an organization, a task, an experience, a book, a film,
  a goal or a question: to Notion's trash.
- New tool for apps: `remove_paper`, when the user deletes a paper: to Notion's trash. An agent can
  propose the same with the operation **DELETE**, for everything that an app can delete: add DELETE to the options of Operation in the Assistant Queue.
- Optional, for the References tab of the app's Opportunities page: a select **Referee** in People (TO-ASK, ASKED, AGREED,
  DECLINED), a select **Referee Rank** in People (FIRST, SECOND, BACKUP) and a database **Reference Letters** (Person: relation to People, Opportunity: relation to Opportunities, Status:
  TO-SEND, REQUESTED, SENT, DROPPED, Notes). Run `overview(refresh=true)` after adding them.
- Screen time from an iPhone: a Shortcut sends each day's apps to `POST /health/screen` (docs/screen-time.md; the
  same token as sleep). To use it, add to Daily Check-In a number **Screen time** and a text **Screen time apps**,
  then run `overview(refresh=true)`. New tool: `set_app_category`, when the user corrects an app's category.
- Page content keeps its links, as Markdown (`Fees [here](https://…)`); before, only the word was
  left. New tool for apps: `tick_todo`, a box inside an item's page. Nothing to change in Notion.
- `propose` needs a `summary`: what the agent changed, in fewer than 20 words. It opens the row's Reason /
  Evidence ("What changes: …"). New tool for apps: `change`, a waiting change as its page before and after.
- A proposal can replace the text of a page: a `body` that starts with the line `Replaces the page.`
- The page of an opportunity has one shape: `propose` refuses an agent's text with other headings, repeated or
  empty sections, long lines, or a new opportunity without its main properties, and answers with the shape
  (`page_shape.py`; the guide shows it too). What the user writes is never checked.
- An opportunity's Deadline is the final day to apply; its rounds go in the page, under Dates. `propose` refuses a
  Deadline that is only a round, and an Apply By the user didn't choose.
- New tool for apps: `remove_opportunity`, when the user deletes one: to Notion's trash.
- Optional, for the app's Opportunities page: add a select property **Priority** to Opportunities, with the
  options FIRST, SECOND and BACKUP. The page then groups what to apply to by it.
- New tool for apps: `write_page`, the user's own edits to the text of an item's page, line by line.
- Optional, for the app's Opportunities page: add a date property **Apply By** to Opportunities,
  the day you want to send an application (the Deadline stays the official one). Both templates
  have it. Without it the page uses the deadline.
- `habits_status`: a day not marked as logged is unknown, not missed. Percentages, averages and how long a
  habit has been quiet count only logged days (or days with a log of it); a streak goes over up to 3 such
  days in a row. Without any day marked, nothing changes.

- Sleep from an Apple Watch: an iPhone Shortcut sends it each morning to `POST /health/sleep`
  (docs/apple-watch.md; `PERSONAL_AGENT_HEALTH_TOKEN`, off without it). Sleep hours and Wake-up time
  fill by themselves in Daily Check-In; what the user typed is never overwritten. Optional structure:
  Daily Check-In gains Fell asleep, Sleep quality, Deep sleep, REM sleep, Time awake, HRV, Breathing
  rate and Resting heart rate (numbers); run `overview(refresh=true)` after adding them.

- Fixed: `unlog_habit` was missing from the server's tools, so un-ticking a habit in the app failed.
- Workouts can have distance, heart rate and calories, from a second iPhone Shortcut (docs/apple-watch.md).
  Optional structure: Habits Log gains Distance, Heart rate and Calories (numbers).

- Updating is faster: the running server looks for changes in Notion every 3 minutes, and keeps its
  copy on disk, so a restart no longer reads everything again. Nothing to change.

- Workouts from an Apple Watch: an iPhone automation sends when a workout starts and ends to
  `POST /health/workout` (docs/apple-watch.md; the same token as sleep), and it becomes a log of the
  habit you chose. A log made by hand that day gets the minutes instead. Optional structure: Habits Log
  gains Minutes (number); run `overview(refresh=true)`.

- "This day is logged": Log Complete in Daily Check-In is now ticked by itself when the user logs a
  habit, and by the new tool `set_logged` for any day or range of days (also to bring in the days of an
  old tracker). A check-in (sleep, ratings, a note) no longer ticks it. Nothing to change in Notion.

- Work and life are rated apart: `log_checkin` takes `work_satisfaction`. Structure: Daily Check-In
  gains Work Satisfaction (number); Satisfaction is life outside work. Run `overview(refresh=true)`.

- Faster, and changes no longer fail right after they were made. Notion's search finds a new row
  only some seconds after it was written, and the server searched for the rows it had just
  created ("No queue items in batch…"). It now keeps a live copy of each database, updated by its
  own writes, and fetches only what changed. What the user logs is written first and its history
  row afterwards, in the background. Requests are paced to Notion's limit, and background work
  gives way to the user's. New tools for apps: `snapshot`, `save`, `save_book`. The writing tools
  apps use take a `request_id`, so a click sent twice is written once. Nothing to change in Notion.

- Books are looked up in SBN too, the catalogue of the Italian libraries, for the many Italian
  editions Open Library lacks; covers it doesn't have come from Google Books, without a key. When
  a book isn't found, the message says which catalogues answered. Nothing to change.

- Setup: `uv run setup.py` now also checks the Notion connection, sets the short-ID prefixes
  and prints the Claude Desktop configuration. `--server` creates the token and login
  password; `--person NAME` prepares a server for someone you host (`people/NAME/`). Fixed:
  page links whose title ends in a letter from a to f (such as "…template") were saved with a
  wrong ID. New docs: QUICKSTART.md, HOSTING.md, docs/reference.md (moved out of the README).
  Existing installations need no change.

- Books: new tools `book_lookup(isbn | title)`, `propose_book(isbn?, book?, page?, status?,
  verdict?, date?)`, `fill_books()` and `book_suggestions()`. Details by ISBN come from Open
  Library (Google Books fills gaps; `GOOGLE_BOOKS_API_KEY` optional). Structure change: Books
  gains ISBN (text), Cover (files), Year, Pages, Current Page (numbers), Subjects
  (multi-select), Started and Finished (dates); run `overview(refresh=true)` after adding them.
  Catalogue proposals may create new Subjects/Language options (source "import"). Open
  Library answers are cached for a week in the state folder (openlibrary-cache.json).

- `log_checkin` takes `city`: where you were, only when it changes. Said for today it goes on until
  the next change; for a past day it is that day only, unless `city_until` or `still_there` says
  more. Optional structure for it: Daily Check-In gains City (relation to Cities), Still There
  (checkbox) and City Until (date); run `overview(refresh=true)`.

- New tool `remove_place(place, database)`: when the user removes a city or a country in an app,
  it moves to Notion's trash (restorable for 30 days). Only on the user's own request.
  Optional structure for it: a Cities database (Country, Been There, Liked, Would Live, Notes)
  and a Countries one (Region, Been There, Liked, Appeal).

- `sync_letterboxd` now writes the changes from your own diary at once instead of proposing them.
  Each still has its row in the Assistant Queue (APPLIED, "auto-approved"), and `revert` works.
  Uncertain matches (a similar title, another year, a film found by name only) are still
  proposed, and so is the whole-diary import. `LETTERBOXD_AUTO=0` brings approval back.
- `movie_watchlist(limit?)` replaces `movie_suggestions` and `movie_feedback`: the unseen
  Letterboxd watchlist as plain data. The taste model below is gone; choosing a film is left to
  the assistant, from the user's ratings and request. Update the app together with the server.
- `movie_suggestions` now ranks with a model that learns the user's taste: kernel ridge
  regression on their Movies ratings over what each film is made of (genres, TMDB keywords,
  director, writers, cast, cinematographer, composer, country, language, decade, length), its
  settings chosen by leave-one-out error on every run. It answers in three `rows` (From your
  watchlist, Best matches for you, All-time greats you haven't seen: from TMDB's 500
  highest-rated films with at least 1000 votes)
  with `why` per film ("Like Happy Together (5★): Wong Kar-wai") and `model` (ratings used,
  typical error, and how far off it was on suggestions the user later rated). `watchlist` and
  `new` are still sent for older apps.
- New tool `movie_feedback(tmdb_id, verdict)`: "not-for-me" leaves a film out of the
  suggestions and counts as a low rating for the model; "seen" leaves it out; "clear" undoes.
  Kept in the server's state folder, not in Notion. No structure change.

- New read-only tool `movie_suggestions(mood?, max_runtime?, limit?)`: what to watch next, from
  the Letterboxd watchlist (kept on the server by `import_letterboxd(watchlist_csv=…)`) and new
  films from TMDB (recommendations for the user's best-rated films, other films by favourite
  directors), ranked by a score from the user's own ratings with the reasons. TMDB answers
  are cached for a week in the state folder. Needs `TMDB_API_KEY`. No structure change.

- New read-only tool `letterboxd_status()`: how the last whole-diary import went (running,
  done with how many changes it proposed, or failed with why). Films from the export are now
  found on TMDB by name and year, so they get details and posters too.

- New tool `import_letterboxd(diary_csv, reviews_csv?)`: the whole diary from Letterboxd's
  data export (the RSS feed only holds recent entries), proposed like `sync_letterboxd`, in
  the background. A first diary entry marked as a rewatch now counts one earlier watch
  (Times Watched) and leaves First Watched empty. A film or a habit day proposed by one
  Letterboxd batch isn't proposed again by another. No structure change.

- `sync_letterboxd` also proposes, per film, First Watched and Times Watched (its diary
  entries; more than one means rewatched), and for each first watch a Habits Log row for
  your film habit (the habit whose name mentions movies or films, or `LETTERBOXD_HABIT`) on
  that day, unless the day is already logged. Structure: add "First Watched" (date) and
  "Times Watched" (number) to Movies, then `overview(refresh=true)`.

- `sync_letterboxd` can fill film details from TMDB (themoviedb.org) when `TMDB_API_KEY` is
  set in `.env` (the v3 API key or the v4 read access token): Year, Director, Country,
  Runtime, Genres, Original Language and Poster, where Movies has these properties and they
  are empty. Films in Movies that aren't in the diary are looked up by name (marked "check
  it"). Still proposals only. Imports may create new select options. Proposals can now set
  a files property to file addresses (external files), and file properties read back as
  their address. Structure: add those properties to Movies (Director, Country, Genres as
  multi-select; Original Language as select; Year, Runtime as numbers; Poster as files), then
  `overview(refresh=true)`.

- New tool `sync_letterboxd(user?)`: reads your public Letterboxd diary (its RSS feed) and
  proposes the Movies changes it implies (new films; for known ones a different rating, a
  later watch, a Comment from your review, or Letterboxd's spelling of the name). Only
  proposals, in one batch, marked "Proposed By: letterboxd"; each diary entry is proposed
  once. Set `LETTERBOXD_USER` in `.env` (or pass `user`). No structure change: it uses
  Movies' Name, Rating, Last Watched and Comment.

- `data` rows now carry the page's `icon`: `{"emoji": …}`, `{"notion": name, "color": …}` for
  Notion's own icon set, or `{"url": …}`; `null` without one. No structure change.

- New tool `unlog_habit(habit, date)`: when the user un-ticks a day in an app, that habit's
  log for the day (the latest, if several) is moved to Notion's trash, where it can be
  restored for 30 days. Only on the user's own request (source "me"); the assistant cannot
  use it. This is the one exception to "nothing is ever deleted". No structure change.

- New read-only tool `data`: the same reads as `find` (`database=`) and `get` (`item=`),
  returned as JSON for apps such as the terminal app. No structure change.
- Proposals can carry a page **body** (Markdown) on CREATE and UPDATE (`propose`, and
  `log_interaction` / `log_conversation` via `body`). It is written as the content of the
  new page when the row is applied.
- **Edit a queue item before approving it.** Each queue row's page now shows the proposal
  as editable text: a Properties section (`Name: value`) and a Body. What you leave there is
  what `apply` writes; you can change values, add properties (e.g. a state) and rewrite the
  body. `queue` / `approve` / `apply` report your edits (✎) and update the Preview column;
  invalid edits block approval (or send an approved row back to PENDING) and nothing is
  written. Guarded changes (closing a goal…) are re-checked on the edited values. Rows
  created before this change keep working as they were. No structure change is needed.
- `agent-mcp --transport http`: serve the MCP endpoint over streamable HTTP (default
  `127.0.0.1:8765/mcp`) so several clients share one running server. Requires
  `PERSONAL_AGENT_TOKEN` in `.env` (bearer auth, checked on every request); stdio stays
  the default. New: `scripts/run-http.sh`, `scripts/com.personal-agent.mcp.plist`
  (launchd), `PERSONAL_AGENT_ALLOWED_HOSTS`. The registry cache file is now written atomically.
- Habit logs and check-ins the user reported are written directly (no approval): the
  queue row is created APPROVED and applied in the same call. Inferred ones, worker
  mode and `AGENT_DIRECT_LOGS=0` still go through approval.
- New tool `review`: the weekly review in one read-only call.
- New tool `log_conversation` and the **Conversations** database (structure change:
  create it with `scripts/add_conversations_db.py --apply`; it adds a "Conversations"
  relation column to Areas, Goals, Open Questions, People and Commitments).
- Domain tools: `log_interaction`, `add_commitment`, `complete_commitment`, `update_item`, `set_inactive`, `add_person`, `add_organization`. `log_habit` now warns about a same-day duplicate only for CHECK habits.
- `habits_status` ranks habits by how far each is from its own rhythm (lapsed, slipping, due, on track) with 28-day and 84-day adherence; weekly targets use a rolling 7 days.
- The workspace map is served from cache even when stale (refreshed in the background, warmed at server start): a cold rebuild took ~70-90s and timed out in Claude Desktop (60s limit).
- Names (titles and IDs of every database) are cached on disk and warmed at server start; reads may be a few minutes old and refresh in the background, writes always use a copy under 30 seconds old. Cold `search` went from 57s to under 1s.
- `agent refresh` (and a `refresh` tool) reload the workspace map and all names now; a running server adopts a newer on-disk copy.
- Habit tools: `log_habit`, `log_checkin` (both propose via the queue) and `habits_status` (read-only).
- Write path through the Assistant Queue: `propose`, `queue`, `approve`, `reject`,
  `apply`, `revert`. Validation against the schemas, duplicate and one-per-day
  checks, conflict check on update, `$N` references inside a batch, guards for
  goals/questions and context changes, `AGENT_MODE=worker`, no delete.
  Structure change: the Assistant Queue database needs the columns listed in the
  README (optional: Result, Applied At). Offline tests in `tests/`.
- New tool `search`: items by title or ID across all databases and pages.
- `get` takes a list of items (at most 10) and an `offset`; pages over 8000
  characters are cut with a notice saying how to read the rest. `find` and
  `agenda` also say when a row cap hides results.
- Every argument now has its own description in the tool schema (shown by
  `agent server list --full`); the tool descriptions are shorter.
- Each tool call is logged to `logs/calls.jsonl` (tool, arguments, time, Notion
  requests, result size, error, and whether it came from a model or the
  terminal); `agent server log [N]` shows the latest.
- MCP server (`agent-mcp`) and CLI (`agent`) with a first tool: `overview`,
  which maps the workspace from the root page (sections, pages, databases,
  descriptions, item counts).
- The server's tools are run from the terminal with `agent server <tool>` (was
  `agent <tool>`); `agent server list` shows every tool, its syntax and the
  description the model reads. `agent eval` is unchanged.
- Failures are now real MCP errors (`is_error`), not normal-looking text: bad
  arguments, unknown names and Notion refusals reach the model as an error
  result with the same readable message; unexpected crashes are logged with a
  traceback. Ambiguous names ("which one?") are still ordinary text.
- `find`: rows of any database filtered by property values (dates like
  `today`/`+7d`, select options, links by name with fuzzy matching), with
  links shown as names.
- `get` (one item with links and page content, by ID, link or title),
  `person` (fuzzy name lookup) and `agenda` (dated items in a period, plus
  overdue ones).
- The agent guide is served by the server: `guide` tool, `start-session`
  prompt and `guide://agent` resource.
- `agent eval`: regression cases for the tools (`evals/`).

## 0.1.0 - 2026-10-20
- First version: agent guide (`AGENT.md`) and Notion template.

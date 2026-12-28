# Screen time from an iPhone

An iPhone Shortcut sends which apps you used and for how long. No paid app, and nothing to type: the phone
lists the apps, the server does the rest. It needs iOS 26 or later (that's when Shortcuts got the action **Get
App & Website Activity**), with Settings > Screen Time > App & Website Activity on.

Add two properties to Daily Check-In, with these exact names, then run `overview(refresh=true)`:

| Property | |
|---|---|
| Screen time (number) | minutes that day |
| Screen time apps (text) | one line an app: `48m Instagram (Social)` |

The full list stays on your server (`.state/health.sqlite`). The address is `https://<your server>/health/screen`
and the token is the one of [sleep](apple-watch.md) (`PERSONAL_AGENT_HEALTH_TOKEN`).

## The Shortcut, made by your Mac

On the `app` branch, in the app's folder:

```sh
python3 macos/screen_time_shortcut.py
```

It opens "Screen time" in Shortcuts, ready to add: check the address, paste the token (without "Bearer"). With
iCloud on for Shortcuts it reaches the iPhone by itself. There, press play once and allow what it asks. The first
time it sends the last 28 days, which is all iOS keeps; the server then takes some minutes to bring them to Notion.

If you share Screen Time between devices, open the Shortcut and set **Device** to your iPhone in Get App & Website
Activity: otherwise the Mac's hours count too.

## Every morning, by itself

Add **Run Shortcut** > "Screen time" as the last action of "Sleep". If you don't use that one: Shortcuts >
Automation > **App** > one you open every morning > Is Opened > Run Immediately > "Screen time". It first asks the
server how many days are missing, so when yesterday is already there it stops at once, and a missed morning is
picked up the next one.

## By hand

1. **Text**: `days?`
2. **Get Contents of URL**: the address, Method **POST**, Header `Authorization` = `Bearer <the token>`, Request
   Body **File** = the Text.
3. **Get Numbers from Input**: Contents of URL.
4. **Repeat** (Numbers) times. Inside it:
   1. **Adjust Date**: subtract **Repeat Index** days from Current Date.
   2. **Format Date**: Adjusted Date, Custom, `yyyy-MM-dd`.
   3. **Date**: `[Formatted Date] 00:00:00`, and another **Date**: `[Formatted Date] 23:59:59`.
   4. **Get App & Website Activity**: all activity, between the two dates. (Only whole days work: iOS gives nothing
      for an hour.)
   5. **Repeat with Each** item of Activity: **Round Number** (Repeat Item 2 > Duration, in minutes; to the
      hundredths), then **Text**: `[Rounded Number] | [Repeat Item 2 > App]`.
   6. **Text**: `#day [Formatted Date]`, a new line, `[Repeat Results]`.
5. **Text**: `#screen time`, a new line, `[Repeat Results]`.
6. **Get Contents of URL**: as in 2, with File = this Text.

## How it decides

- Websites are left out: their time is already in the browser's. So are the system's own screens.
- iOS doesn't give the categories. Common apps are listed in `screen.py`; any other is looked up by name in the App
  Store (Apple receives the app's name, nothing else), once. What it can't find is "Other". Change a category in the
  app, under Tracking > Screen time, or with `set_app_category`: it holds from then on, and for the past too.
- A number you typed in Notion is never replaced. Screen time doesn't mark a day as logged.

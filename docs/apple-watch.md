# Sleep from an Apple Watch

The watch writes your sleep to the Health app. An iPhone Shortcut sends it to your server, which
fills that morning's Daily Check-In. No paid app; the samples stay on your server
(`.state/health.sqlite`) and only the night's numbers go to Notion.

| Property (number) | |
|---|---|
| Sleep hours, Wake-up time | already there |
| Fell asleep | as a decimal hour, like Wake-up time (23.5 = 23:30) |
| Sleep quality | 0 to 100, from the fourth night (below) |
| Deep sleep, REM sleep, Time awake | minutes |
| HRV, Breathing rate | average while asleep |
| Resting heart rate | the day's; it arrives with the next sync |

The new ones are optional: add those you want to Daily Check-In, with these exact names, then run
`overview(refresh=true)`. Anything you type yourself is never overwritten.

## 1. The server

```sh
echo "PERSONAL_AGENT_HEALTH_TOKEN=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')" >> .env
sudo systemctl restart personal-agent
grep HEALTH .env            # the token, for the Shortcut
```

This token can only send sleep and workouts, and ask when the last workout was. It can't read anything else, and your main token isn't on the phone.

## 2. The Shortcut (on the iPhone)

Shortcuts > + , name it "Sleep", and add six actions. In every **Find Health Samples**: Start Date is
in the last **3 days**, sort by Start Date (oldest first), **Limit off**.

1. **Find Health Samples**: Sleep
2. **Find Health Samples**: Heart Rate Variability
3. **Find Health Samples**: Respiratory Rate
4. **Find Health Samples**: Resting Heart Rate
5. **Text**, as below. Each `[…]` is a variable: insert the result of that search, tap it, and choose
   the detail. For every date also set Date Format: **ISO 8601** with **Include ISO 8601 Time** on.
6. **Get Contents of URL**: `https://<your server>/health/sleep`, Method **POST**, Header
   `Authorization` = `Bearer <the token>`, Request Body **File** = the Text.

```
#sleep start
[Sleep: Start Date]
#sleep end
[Sleep: End Date]
#sleep stage
[Sleep: Value]
#hrv date
[Heart Rate Variability: Start Date]
#hrv value
[Heart Rate Variability: Value]
#breathing date
[Respiratory Rate: Start Date]
#breathing value
[Respiratory Rate: Value]
#resting date
[Resting Heart Rate: Start Date]
#resting value
[Resting Heart Rate: Value]
```

Run it once and allow Health and the server. It answers with the night
("Sat 26 Dec: slept 7:20, 23:30 → 7:00") or with what is wrong.

## 3. Every morning, by itself

Shortcuts > Automation > + > **App** > one you open every morning > Is Opened > **Run Immediately** >
"Sleep". Not a time of day: Health can't be read while the iPhone is locked. Running it several times
is fine, and a missed day is picked up the next one.

## How it decides

- A night is filed under the day you woke up. Awake for more than 3 hours splits it in two; less than
  2 hours asleep is a nap and is ignored.
- Sleep quality is not Apple's Sleep Score, which apps can't read. It uses the same split with its own
  rules: duration 50 (all at 8 hours, none at 3), bedtime 30 (all within 30 minutes of your median of
  the last 13 nights, then 1 less every 5 minutes), interruptions 20 (all up to 10 minutes awake, then
  1 less every 3). Change them in `quality()` in `sleep.py`.
- A stage name or a date it doesn't know is refused, never guessed.

# Workouts

When a workout on the watch ends, it becomes a log of the habit you chose, with its time and minutes.
Add a number property **Minutes** to Habits Log, then run `overview(refresh=true)`. The server and its
token are the same as for sleep.

## The Shortcut

iPhone > Shortcuts > Shortcuts tab > **+**, name it "Workout". Two actions, each found with the search
at the bottom:

1. **Text**. Tap inside it, insert the variable **Shortcut Input**, type one space, insert **Current
   Date**. Tap Current Date in the text: Date Format **ISO 8601**, **Include ISO 8601 Time** on.
2. **Get Contents of URL**: `https://<your server>/health/workout`. Open the arrow: Method **POST**;
   Headers: `Authorization` = `Bearer <the token>`; Request Body **File** = the **Text** above.

Press play once. "should be a habit and a time" is the right answer: the server was reached and the token
works, only the habit is missing because no workout started it.

## One automation per habit

Shortcuts > Automation tab > **+** > **Apple Watch Workout**:

1. Workout Type: choose every type that counts for that habit.
2. Tick both **Starts** and **Ends**; choose **Run Immediately**; Next > New Blank Automation.
3. Add **Text**: the habit's name exactly as in Notion (or its ID, like `HAB-2`), nothing else.
4. Add **Run Shortcut**: choose "Workout"; open the arrow and set Input to the **Text** above.

On the watch nothing changes: open Workout, start the type, end it when you're done. A workout you don't
start isn't recorded.

## How it decides

- The times come in pairs: a start, then an end within 8 hours. Under 2 minutes is a mistake and is
  ignored. If one of the two is missing, it's logged without minutes when the next workout of that habit arrives.
- Each time is sent on its own, so one that happens without signal is lost: type the minutes in the app.
  The server also takes many lines at once, if you'd rather collect them in a file on the phone and send
  it whole. A log you remove isn't made again.
- If you already logged that habit by hand that day, your log gets the minutes; no second one is made.

# Distance, heart rate and calories

Add three more number properties to Habits Log: **Distance** (km), **Heart rate**, **Calories**. Then a
second Shortcut, "Workout details", asks the server for the newest workout of the last 3 days that has
none of them, reads Health between its start and end, and sends the numbers. It also fills logs typed by
hand, if they have a time and Minutes and their habit is in the category Health. What you typed stays.

The phone must be unlocked, since Health can't be read otherwise: run it from the Sleep Shortcut (last
action: Run Shortcut), or by hand.

1. **Text**: `details?`
2. **Get Contents of URL**: as in "Workout" (same address, POST, Authorization), File = that Text.
3. **If** Contents of URL **contains** `:` (with no workout to fill, the server answers "none"). All that
   follows goes inside the If; delete Otherwise.
4. **Get Dates from Input**: Contents of URL.
5. **Get Item from List**: First Item of Dates. Rename the result "Start".
6. **Get Item from List**: Last Item of Dates. Rename the result "End".
7. **Find Health Samples**: Type is Walking + Running Distance; Start Date **is between** Start and End;
   Source is your watch (the iPhone counts the same steps again). Unit **km**.
8. **Calculate Statistics**: **Sum** of those Health Samples.
9. **Find Health Samples**: Type is Heart Rate; same dates.
10. **Calculate Statistics**: **Average**.
11. **Find Health Samples**: Type is Active Energy (Active Calories); same dates. Unit **kcal**.
12. **Calculate Statistics**: **Sum**.
13. **Text**, on five lines (the second is the variable Contents of URL of step 2):

        details
        [Contents of URL]
        distance [Statistics of step 8]
        heart [Statistics of step 10]
        calories [Statistics of step 12]

14. **Get Contents of URL**: as in step 2, File = this Text.

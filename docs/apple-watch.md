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

This token can only send sleep. It can't read anything, and your main token isn't on the phone.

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

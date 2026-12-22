# Hosting it for yourself and others

How to keep the server always on, so it works from Claude on the web and phone, and how to
run one for each person you trust. The commands are for Linux with systemd (written for a
Jetson, user `jetson`, repo in `/home/jetson/personal-agent`). If yours differ, edit `User`
and the paths in the `scripts/*.service` files you use.

**One person = one server.** Each has their own settings, port, password, logs and address,
so nobody's assistant can reach someone else's Notion.

**Say this to anyone you host:** you hold their Notion token and their call log, so you could
technically read their data. If they aren't fine with that, they should use path B of the
[quick start](QUICKSTART.md).

## Your own server

1. `uv run setup.py --server`. Leave the public address empty the first time.
2. Publish port 8765 with [Tailscale Funnel](https://tailscale.com/docs/features/tailscale-funnel):
   ```bash
   sudo tailscale funnel --bg 8765
   tailscale funnel status          # shows your https://….ts.net address
   ```
3. Run `uv run setup.py --server` again and paste the address.
4. Start it and keep it running:
   ```bash
   sudo cp scripts/personal-agent.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now personal-agent
   ```
5. Add `https://<your address>/mcp` in Claude (quick start, path A, points 3 and 4). The
   password is in `.env`: `grep OWNER_PASSWORD .env`.

## Add a person

The example is `marco`. Ask him to do steps 1 and 2 of the [quick start](QUICKSTART.md) and
to give you his token, root page link, language and time zone.

### 1. Give him an address

Claude only connects to the standard HTTPS port (443), and your own server already uses it
on your machine's name. So each person needs their own **hostname**. Two ways:

**With a second Tailscale node (free, no domain needed).** It runs next to your normal
Tailscale, which is not touched:

```bash
sudo cp scripts/tailscale-person@.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now tailscale-person@marco
alias ts-marco='sudo tailscale --socket=/run/tailscale-marco/tailscaled.sock'
ts-marco up --hostname=agent-marco     # opens a login link: use your own Tailscale account
ts-marco funnel --bg 8766              # his port: 8766 for the first person, then 8767…
ts-marco funnel status                 # his address: https://agent-marco.<tailnet>.ts.net
```

In the Tailscale admin console, turn off key expiry for the new machine, or his address
stops working when the key expires.

**With a domain of yours on Cloudflare.** Add a
[Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/)
hostname such as `marco.example.com` that points to `http://localhost:8766`.

### 2. Create his settings

```bash
uv run setup.py --person marco
```

It asks for his details and the address, creates his password, and checks his Notion. All of
it stays in `people/marco/`, which git ignores. Check that `PERSONAL_AGENT_PORT` in
`people/marco/.env` is the port you published.

### 3. Start his server

```bash
sudo cp scripts/personal-agent@.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now personal-agent@marco
curl -s https://agent-marco.<tailnet>.ts.net/.well-known/oauth-authorization-server
```

The last command should print some JSON. An error means the address or the server isn't up:
`journalctl -u personal-agent@marco -n 50`.

### 4. Send him two things

The address with `/mcp` at the end, and the password
(`grep OWNER_PASSWORD people/marco/.env`), in person or in an encrypted chat. He continues
from quick start, path A, point 3.

## Remove a person

```bash
sudo systemctl disable --now personal-agent@marco tailscale-person@marco
rm -r people/marco
sudo rm -r /var/lib/tailscale-marco
```

Then delete the machine in the Tailscale admin console, and ask him to delete the connection
in Notion's developer portal, which cancels the token. Two cache files named after his root
page also stay in `.cache/`: `rm -r .cache` clears them (it is rebuilt when needed). His
Notion is his: nothing there changes.

## Everyday tasks

| Task | Command |
|---|---|
| Is it running? | `systemctl status 'personal-agent*'` |
| Read a log | `journalctl -u personal-agent@marco -n 50` |
| Test someone's Notion connection | `uv run setup.py --check --person marco` |
| Change someone's settings | `uv run setup.py --person marco`, then restart |
| New password | Edit it in their `.env` (at least 12 characters), then restart |
| Log every assistant out | Delete `oauth.json` in their `state/` folder (yours: `.state/`), then restart |
| Restart one / all | `sudo systemctl restart personal-agent@marco` / `sudo systemctl restart 'personal-agent*'` |

**Update everyone.** They all run the same code:

```bash
git pull && uv sync && sudo systemctl restart 'personal-agent*'
```

Read [CHANGELOG.md](CHANGELOG.md) first: "structure change" means each person has to add
something in their own Notion.

**Backups.** The data is in Notion. On this machine, only `.env`, `.state/` and `people/` are
not in git. They contain secrets, so keep any copy encrypted.

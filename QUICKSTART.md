# Quick start

You will end up with your own Notion workspace and an assistant that can read it and
propose changes to it. Allow about half an hour, plus whatever time you want to spend
writing about yourself.

You need a Notion account and a Claude account. Then pick a path at step 3:

| | Path A: someone hosts it for you | Path B: on your own computer |
|---|---|---|
| You install | nothing | the server (Mac or Linux) |
| Works in | Claude on the web, desktop and phone | Claude Desktop, on that computer |
| Who can read your data | you, Claude, and technically the person hosting | you and Claude |

## 1. Copy the Notion template

1. Open the [blank template](https://personal-assistant-template.notion.site/Personal-Agent-Blank-template-43e3920e80bd811c9062fa7aef8f0070)
   and click the **Duplicate** icon at the top right (two overlapping squares). Sign in to
   Notion if it asks. Duplicate it once: a second copy in the same workspace can't have the
   same short IDs.
2. To see what a filled one looks like, open the [example](https://personal-assistant-template.notion.site/Personal-Agent-Example-invented-data-43e3920e80bd81a394b4fba1cef206a5). The
   person in it is invented. Look at it in the browser; you don't need to duplicate it.

The top page of your copy is your **root page**. You can rename it.

## 2. Create a Notion token

The token is a key that opens only the pages you choose.

1. Go to [Notion's developer portal](https://app.notion.com/developers/connections), check
   you are in the right workspace, and select **New connection**.
2. Name it `personal-agent`, choose **API token**, and create it.
3. In its **Configuration** tab, allow it to **read**, **update** and **insert** content.
   Copy the **API token**.
4. Open your root page in Notion: **•••** (top right) → **Connections** →
   **+ Add connection** → `personal-agent`. The pages inside it are included.

Treat the token like a password.

## 3. Path A: someone hosts it for you

1. Give the person hosting your **token**, the **link of your root page**, your
   **language** and your **time zone**. Hand over the token in person or in an encrypted
   chat, not by email.
2. They send you back an **address** ending in `/mcp` and a **password**.
3. In Claude on the web or desktop, open
   [Connectors](https://claude.ai/customize/connectors) → **Add** → **Add custom connector**.
   Paste the address, continue, keep the sign-in method it detects (OAuth), and add it.
   Free Claude plans allow one custom connector.
4. Click **Connect**. A login page opens on the address you were given: type the password.

Go to step 4.

## 3. Path B: on your own computer

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) (it brings Python
   with it) and [git](https://git-scm.com/downloads).
2. In a terminal:
   ```bash
   git clone https://github.com/francesco-dorati/personal-agent.git
   cd personal-agent
   uv run setup.py
   ```
   Setup asks for your name, root page link, language, time zone and token. It then checks
   that Notion answers and offers to set the short IDs (`INT-14`, `HAB-1`…): say yes.
3. Setup ends by printing a block of text. In
   [Claude Desktop](https://claude.com/download): **Settings → Developer → Edit Config**,
   and paste it in the file that opens. If the file already has `"mcpServers"`, add only
   the `"personal-agent"` part inside it.
4. Quit Claude Desktop completely and open it again.

## 4. Check that it works

In a new chat, ask:

> Use personal-agent to give me an overview of my workspace.

You should get the list of your sections and databases. If not, see
[If something goes wrong](#if-something-goes-wrong).

## 5. Fill it in

Start with what helps the assistant most, and leave the rest for later:

1. **Profile**: who you are, in a few lines.
2. **Priorities** and **Constraints**: what matters now, and what limits you.
3. **Areas** and **Goals**: the parts of your life you want help with.
4. **Habits**: two or three, no more.

You can write in Notion, or tell the assistant:

> Use personal-agent. Ask me what you need to fill in my Profile, Priorities and Areas,
> one question at a time, then propose the entries.

## 6. How changes work

- The assistant **proposes**, you **approve**. Every change waits in the **Assistant
  Queue** in Notion until you say yes, in the chat or there.
- Habits and check-ins you report ("I went running", "slept 7 hours") are written at once.
- It never deletes your items: it marks them inactive. An applied change can be reverted.

Things to try:

> What's on my plate this week?
>
> I met Anna today, we agreed I'd send her the draft by Friday.
>
> Do my weekly review.

## If something goes wrong

On path A, ask the person hosting. On path B, run `uv run setup.py --check` first: it
tests the connection and says what is wrong.

| What you see | What to do |
|---|---|
| "Notion refused the token" | Copy the token again (step 2) and re-run `uv run setup.py` |
| "cannot see the root page" | Add the connection to the root page (step 2, point 4) |
| "No databases there" | The link is not the top page of your copy. Re-run setup with the right one |
| Claude doesn't mention personal-agent | Quit Claude Desktop completely and reopen it. Check the config file has no missing comma or bracket |
| A new database or property isn't seen | Ask Claude to "refresh the overview" |

More: [all tools and settings](docs/reference.md) · [hosting it for others](HOSTING.md) ·
[what is in the Notion template](notion/README.md)

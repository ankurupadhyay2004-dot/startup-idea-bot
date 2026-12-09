# 🤖 Startup Idea Bot

An open-source bot that researches trends **day and night** and sends you on Telegram:

- 📈 **A trend report every 6 hours**: what's rising in Indian news, Google searches, startup media, Reddit and Hacker News, plus quick idea sparks.
- 💡 **A full startup idea every week**: problem, users, why now (with real source links), money model, running cost, competition check, 4-week MVP plan, risks, and assumptions to test.
- 💬 **Ideas on demand**: message the bot ("idea for farmers") and it researches one for you.

It runs on **GitHub Actions (free)** with an **open-source AI model (Qwen 2.5 via Ollama)**. No paid APIs and no API keys except your own Telegram bot.

Default focus: **Bharat (Tier 2/3 and village India), apps that cost almost ₹0 to run and earn from ads, plus anything strongly trending.** Change it any time (see [Customise](#️-customise)).

---

## 💸 What it costs

| Item | Cost |
|---|---|
| GitHub repo + Actions | ₹0 for a **public** repo* |
| AI model (Ollama + Qwen 2.5) | ₹0, open-source, runs on GitHub's machine |
| Telegram bot | ₹0 |

\* As far as I know, GitHub Actions minutes are free for public repositories. Private repos get only a limited number of free minutes per month, and this bot runs 4 times a day plus a message check every 15 minutes, so it would likely use them up. Check GitHub's current pricing page.
**Trade-off:** in a public repo, anyone can see your trend reports and ideas. If that bothers you, use the [run on your own computer](#-optional-run-on-your-own-computer) option instead.

---

## 🚀 Setup (about 15 minutes, one time)

### 1. Create your Telegram bot
1. Open Telegram and search for **@BotFather**.
2. Send `/newbot`, choose a name (e.g. *My Idea Bot*) and a username ending in `bot`.
3. BotFather gives you a **token** like `123456789:AAH...`. Copy it.

### 2. Find your chat ID
1. Open your new bot in Telegram and send it any message (e.g. `hi`).
2. In a browser, open (put your token in):
   `https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates`
3. Find `"chat":{"id":123456789`. That number is your **chat ID**. Copy it.

### 3. Put the code on GitHub
1. Create a free account at github.com (if you don't have one).
2. Click **New repository** → name it `startup-idea-bot` → choose **Public** → **Create**.
3. Click **uploading an existing file** and drag in **all** files and folders from this zip, including the **`.github`** folder.
   - On Mac, hidden folders: press `Cmd + Shift + .` in Finder to see `.github`.
   - Easier alternative: GitHub Desktop, or `git push` if you know git.
4. Click **Commit changes**.

### 4. Add your secrets
Repo → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**:

| Name | Value |
|---|---|
| `TELEGRAM_BOT_TOKEN` | the token from step 1 |
| `TELEGRAM_CHAT_ID` | the number from step 2 |

### 5. Allow the bot to save its data
Repo → **Settings** → **Actions** → **General** → *Workflow permissions* → select **Read and write permissions** → **Save**.

### 6. Start it
1. Open the **Actions** tab. If asked, click **I understand my workflows, go ahead and enable them**.
2. Click **Trend reports and ideas** → **Run workflow** → mode **idea** → **Run workflow**.
3. Wait. The first run downloads the AI model (~4.7 GB) and can take **30–60 minutes** *(assumption: speed depends on GitHub's free machine)*.
4. You'll get your first idea on Telegram. 🎉

After that everything is automatic. Send `/help` to your bot to see the commands.

---

## 💬 Telegram commands

| Message | What happens |
|---|---|
| `/idea` | Researches a fresh startup idea now |
| `/idea farmers` | Idea on a topic you choose |
| any normal text, e.g. `idea for students` | Same as `/idea <your text>` |
| `/trends` | Trend report now |
| `/frequency 7` | Weekly ideas (any number of days 1–60, e.g. `/frequency 1` = daily) |
| `/focus women in villages` | Adds a permanent extra focus to all research |
| `/focus reset` | Removes the extra focus |
| `/pause` / `/resume` | Stops / restarts automatic reports and ideas |
| `/status` | Shows settings and last run times |
| `/help` | Shows all commands |

Only **your** chat ID is obeyed; messages from anyone else are ignored.

⏱ **Response time:** GitHub checks messages every ~15 minutes (GitHub sometimes delays scheduled runs), then the AI run takes ~20–60 minutes. So an on-demand idea usually arrives within about an hour *(assumption)*. Want instant replies? See [run on your own computer](#-optional-run-on-your-own-computer).

---

## 🕐 Schedule

| What | When |
|---|---|
| Collect trends + trend report | Every 6 hours: 05:30, 11:30, 17:30, 23:30 IST |
| Full startup idea | When due (default every 7 days), at the next 6-hourly run |
| Check Telegram messages | Every ~15 minutes |

The first automatic run sends an idea straight away; after that the weekly clock runs from the last idea. Topic requests (`/idea farmers`) don't reset the weekly clock.
To change the 6-hour timing, edit the `cron` line in `.github/workflows/main.yml` (times are in UTC).

---

## 🔎 Where it researches

| Source | What it gives |
|---|---|
| Google Trends India (RSS) | What Indians are searching right now |
| Google News search (English + Hindi) | News about Bharat, rural smartphone use, small-town business, app trends |
| Inc42, YourStory, Entrackr | Indian startup and funding news |
| Product Hunt, TechCrunch Startups | New products and global startup news |
| Reddit (r/india, r/IndianStartups, r/developersIndia, r/SideProject, r/startups, r/AppIdeas, r/Entrepreneur) | Real people's problems and requests |
| Hacker News (front page + Show HN) | Tech trends and new tools |

**Not included:** X/Twitter, Instagram, Facebook, LinkedIn. As far as I know, they have no free official access for this, and scraping them goes against their terms.
Add or remove sources in `config.yaml`. If a source fails (some sites may block GitHub's servers), the run continues and the report lists what failed.

---

## ⚙️ Customise

Everything is in **`config.yaml`**:
- `focus`: what kind of ideas you want (plain English, the AI reads it every run)
- `sources`: feeds, Google News searches, subreddits
- `scoring`: what matters most when picking the winning idea (weights)
- `ideas.candidates_per_run`: how many ideas to brainstorm before picking one

**Change the AI model:** Repo → Settings → Secrets and variables → Actions → **Variables** tab → New variable `IDEABOT_MODEL`:
- `qwen2.5:7b` (default): good balance
- `qwen2.5:3b`: faster, lower quality
- any other model from the Ollama library that fits in the machine's memory

---

## 🧠 How it works

```
Every 6 h ─► collect signals (news, searches, posts) ─► AI finds trends ─► 📈 Telegram report
                                     │
Weekly / on request ─────────────────┴─► AI: trends → themes → 6 ideas → strict scoring
                                         → deep-dive on the winner → 💡 Telegram + report file
```

- Python (not the AI) keeps all links, so **every link in a report is a real collected source**.
- The AI is told to mark anything not backed by sources as **(Assumption)**.
- Past ideas are remembered (`data/history.json`) so it doesn't repeat itself.
- All reports are saved in `reports/trends/` and `reports/ideas/`.

---

## 💻 Optional: run on your own computer

Gives instant Telegram replies and keeps everything private.
1. Install Python 3.10+ and Ollama (ollama.com), then: `ollama pull qwen2.5:7b`
2. In this folder: `pip install -r requirements.txt`
3. Set your Telegram details:
   - Windows (PowerShell): `$env:TELEGRAM_BOT_TOKEN="..."; $env:TELEGRAM_CHAT_ID="..."`
   - Mac/Linux: `export TELEGRAM_BOT_TOKEN=... TELEGRAM_CHAT_ID=...`
4. Commands:
   - `python -m ideabot cycle --mode idea`: idea now
   - `python -m ideabot cycle --mode trends`: trend report now
   - `python -m ideabot listen --loop`: answers Telegram instantly while it runs

If you use `listen --loop`, **disable** the *Telegram commands* workflow on GitHub so both don't read the same messages.
*(Assumption: a 7B model needs roughly 8 GB+ free RAM; use `qwen2.5:3b` on smaller PCs.)*

**Test without internet or AI:** `python -m ideabot cycle --mock --no-send` uses fake sample data (clearly labelled SAMPLE).

---

## ⚠️ Honest limitations

- A small open-source model on a free CPU machine is **much weaker than top paid AI**. Treat ideas as **starting points to validate**, not finished research.
- Runs are slow (*assumption:* ~20–60 minutes each on GitHub's free machine).
- The bot doesn't check the Play Store for competitors itself. Each idea report gives you a Play Store search link and related news to check.
- GitHub may disable scheduled workflows in repos with no activity for 60 days. The bot's own commits should keep it active *(assumption)*. If runs stop, re-enable them in the Actions tab.

## 🛠 Troubleshooting

| Problem | Fix |
|---|---|
| No Telegram message | Check both secrets; in Actions open the run log and look for "Telegram send failed" |
| `Chat not found` | You must send your bot a message first (setup step 2) |
| Push / permission error | Setup step 5 (Read and write permissions) |
| Run is very slow or crashes | Set variable `IDEABOT_MODEL` = `qwen2.5:3b` |
| `/idea` does nothing | Check the *Telegram commands* workflow is enabled and its last run succeeded |
| Report says many sources failed | Normal for some sites. Edit `config.yaml` to replace them |

---

MIT License. Free to use, change and share.

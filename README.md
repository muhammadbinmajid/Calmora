# Calmora

> **About this repository:** This is a recently uploaded version of a project I developed earlier. It was built in November and December 2026. The commit history here may not show every stage of the work.

A mental health and well-being desktop app built with **Python, CustomTkinter and SQLite**.
It runs on Windows and macOS. The look follows the Figma design: dark-green sidebar,
cream background, pastel cards and serif headings.

## Setup

1. Install **Python 3.10 or newer** from python.org.
   - On Windows, tick "Add Python to PATH" during install.
   - On macOS, use the python.org installer. It includes Tk; the Homebrew Python may not
     (if you see a `tkinter` error, run `brew install python-tk`).
2. Open a terminal in this folder and create a virtual environment:

   ```bash
   # Windows
   python -m venv .venv
   .venv\Scripts\activate

   # macOS
   python3 -m venv .venv
   source .venv/bin/activate
   ```

3. Install the dependencies (**customtkinter** and **Pillow**):

   ```bash
   pip install -r requirements.txt
   ```

4. Run the app:

   ```bash
   python main.py        # Windows
   python3 main.py       # macOS
   ```

The app starts quietly. `python main.py --info` prints the build number, the data folder
and the Landbot settings, which helps when something isn't working.

## Accounts in the included database

| Role | Email | Password |
|---|---|---|
| User | demo@calmora.app | Calmora#Demo1 |
| Professional (Dr Amara Okafor) | amara@calmora.app | Calmora#Pro1 |
| Professional (Daniel Hughes) | daniel@calmora.app | Calmora#Pro1 |
| Professional (Dr Priya Raman) | priya@calmora.app | Calmora#Pro1 |
| Professional (Sofia Martinez) | sofia@calmora.app | Calmora#Pro1 |
| Admin | admin@calmora.app | Calmora#Admin1 |

New user accounts can be made from the **Sign Up** screen. Professional and admin accounts
are made by the admin (Admin page → **+ Create account**).

**What each role sees:**

- **User:** Overview, Mental health survey, TheraBot, Appointment Booking, Journaling,
  Mood Tracking, Goal Tracking, News / Blogs, Resources, Focus & calm.
- **Professional:** My sessions (their appointments, notes, recommendations, suggested
  resources) and the follow-up queue.
- **Admin:** accounts and counsellor profiles, all appointments, the follow-up queue, and
  the **Content** page (News articles with pictures, and Resources).

The backend checks every role (`calmora/core/permissions.py`), not just the sidebar.
**Change these passwords, or delete the accounts, before any real use.**

## Where the data is saved

Everything the app saves is in the **`data`** folder:

| File | What it is |
|---|---|
| `data/calmora.db` | The SQLite database (accounts, moods, journal, goals, surveys, bookings, chats) |
| `data/avatars/` | Uploaded profile pictures (created when needed) |
| `data/article_images/` | Pictures the admin uploads for News articles (created when needed) |
| `data/error.log` | Details of any unexpected error (only appears after one) |
| `data/freeze.log` | Where the code was stuck if the window ever stops responding (only appears then) |

- The included `calmora.db` has the six accounts above (one user, four counsellors and one
  admin), and the articles, resources, survey questions and emergency contacts.
- **Look inside:** close the app and open `data/calmora.db` with *DB Browser for SQLite*.
- **Start fresh:** close the app and delete `data/calmora.db`. A new one is made on the next
  start, with the original sample accounts and counsellors.

**GitHub:** the database is committed to this repository so the app works straight after
cloning. Only demo data belongs in it - never commit a database with real users' journals,
moods or chats. `.env`, logs and caches are left out by `.gitignore`.

## Fonts

Headings use **Fraunces** and other text uses **Inter** (both free, SIL Open Font License,
included in `calmora/assets/fonts`).

- **Windows:** loaded automatically.
- **macOS:** double-click each `.ttf` in `calmora/assets/fonts` and press *Install*.
  Until then, Georgia and Helvetica Neue are used.

## TheraBot (Landbot)

TheraBot is a **guided chatbot with no AI**. The conversation (welcome, disclaimer,
"How are you feeling?", calming tips, talk to someone) is built in Landbot with buttons,
and Calmora shows it inside the TheraBot screen. Without Landbot everything else works and
TheraBot shows **Offline**.

TheraBot checks every **typed** message first. A worrying message is not sent to Landbot:
the app shows emergency help instead and, for an urgent one, adds a support flag to the
staff follow-up queue.

### Setting it up

1. **Landbot plan.** API chat needs Landbot's **Professional** plan (a new account gets a
   14-day trial).
2. **Build the bot** in Landbot as an *API* bot called TheraBot (every Buttons block's own
   arrows must be connected).
3. **API channel.** In Landbot: Channels → API → create a channel, link it to TheraBot and
   copy its **Auth Token**.
4. **Settings file.** Copy `.env.example`, name the copy `.env` (next to `main.py`) and fill in:
   ```
   LANDBOT_TOKEN=paste-the-auth-token
   LANDBOT_WEBHOOK_SECRET=paste-a-long-random-secret
   ```
   Make the secret with `python -c "import secrets; print(secrets.token_urlsafe(24))"`.
   `.env` is in `.gitignore`: **never upload it or share it**.
5. **Public address for replies.** Install cloudflared once
   (`winget install --id Cloudflare.cloudflared` on Windows, `brew install cloudflared` on
   macOS) and keep this running in a second terminal:
   ```
   cloudflared tunnel --url http://127.0.0.1:8765
   ```
   It prints an address like `https://something.trycloudflare.com`.
6. **Hook URL.** In the Landbot API channel, set the Hook URL to
   `https://something.trycloudflare.com/landbot/<your secret>` and save.
   The quick tunnel gets a **new address each time it starts**: update the Hook URL when it does.
7. **Start the app** with `python main.py --info`. It shows `Landbot token: ...XXXX` (the last
   4 characters must match the Auth Token in Landbot), and the TheraBot screen says
   **Connected to Landbot**. Send `hello` in a new chat.

### If it doesn't work

| What you see | What to do |
|---|---|
| Offline · Landbot not connected yet | `.env` is missing, misnamed (`.env.txt`) or not next to `main.py` |
| Landbot set up, but replies can't arrive | `LANDBOT_WEBHOOK_SECRET` is missing, or port 8765 is in use (`LANDBOT_WEBHOOK_PORT` changes it) |
| No reply after sending | The tunnel isn't running, or the Hook URL is old or has the wrong secret |
| "TheraBot isn't set up correctly" | The token was refused: check the last 4 characters |
| A choice button gives "Thanks for writing that..." | In Landbot, that button's own arrow isn't connected |

For real use, a named Cloudflare tunnel or a hosted server gives the webhook a permanent address.

## Project layout

```
main.py              starts the app (python main.py, or --info for start-up details)
requirements.txt     customtkinter and Pillow
.env.example         the format for .env (Landbot token and secret) - copy it to .env
.gitignore           keeps .env, caches and logs out of GitHub
data/                everything the app saves (calmora.db, pictures, logs)
calmora/
  config.py          settings and paths in one place
  core/              the logic - no user-interface code
    database.py      SQLite connection and every table
    seed_data.py     first-run data: questions, counsellors, articles, links, helplines, accounts
    security.py      password hashing and input validation
    permissions.py   roles and access checks
    structures.py    stack, queue, linked list, merge sort, tree, streak
    safety.py        TheraBot's safety check for worrying messages
    rich_text.py     journal bold / italic / underline
    landbot.py       the Landbot connection (sending, webhook, reading replies)
    countries.py     dialling codes and live search
    services/        one class per feature (accounts, mood, goals, journal, booking, ...)
  gui/               the screens (CustomTkinter)
    app.py           the main window, sidebar and page switching
    theme.py         Figma colours and fonts (light and dark)
    widgets.py       shared fields, buttons, dropdowns, calendar, charts
    layout.py        page building blocks (card rows, buttons, sizes)
    pages/           one file per screen group
  assets/            fonts, pictures, icons and flags
```

## Before real use

1. **Emergency numbers** are marked "needs verification". Check every number before launch.
2. **Counsellor profile** is a sample: replace it with real details (Admin → **Edit profile**).
3. **Articles and resource links:** confirm they are the pages you want (Admin → **Content**).
4. **TheraBot's safety phrases** (`calmora/core/safety.py`) should be reviewed by a qualified professional.
5. **Accounts:** change or remove the three accounts above.

## Not built yet (optional)

- Music, Pomodoro, Games, Worry Time, Sprint Tool and the Exposure Hierarchy. The
  **Focus & calm** page lists them as coming soon.
# Calmora

A mental health and well-being desktop app built with **Python, CustomTkinter and SQLite**. It runs on Windows and macOS.
The look follows the Figma design: dark-green sidebar, cream background, pastel cards and serif headings.

## Setup

1. Install **Python 3.10 or newer** from python.org.
   - On Windows, tick "Add Python to PATH" during install.
   - On macOS, use the python.org installer. It includes Tk; the Homebrew Python may not.
2. Open a terminal in this folder and create a virtual environment:

   ```bash
   # Windows
   python -m venv .venv
   .venv\Scripts\activate

   # macOS
   python3 -m venv .venv
   source .venv/bin/activate
   ```

3. Install the dependencies: `pip install -r requirements.txt`. The only ones are **customtkinter** and **Pillow**; Pillow is used for profile pictures.
4. Run the app with `python main.py` (or `python3 main.py` on macOS).

The app starts quietly. `python main.py --info` (and `--dev`) prints a few start-up lines,
which are useful when something goes wrong:

```
Calmora build 2026-12-21 #49 (...)  -  running from D:\Calmora\main.py
Data folder: D:\Calmora\data
Landbot token: not set (TheraBot will show 'Offline')
```

The app works fully without Landbot; only TheraBot needs it (see *Connecting TheraBot to Landbot*).

## Where the data is saved

Everything the app saves is in **one folder inside the project: `data/`**.

| File | What it is |
|---|---|
| `data/calmora.db` | The SQLite database (accounts, moods, journal, goals, surveys, bookings, chats) |
| `data/avatars/` | Copies of uploaded profile pictures (the database stores only the file name) |
| `data/article_images/` | Pictures the admin uploads for News articles (resized copies; the database stores only the file name) |
| `data/error.log` | Unexpected errors, with date, time and full details (only appears after an error) |
| `data/freeze.log` | Where the code was stuck if the window ever stops responding for 6 seconds (only appears then) |
| `data/dev_last_page.json` | The page `--dev` reopens |

- **First run:** `data/calmora.db` is created automatically, with the demo accounts, counsellors, articles, resources and emergency contacts. Nothing has to be set up.
- **Start fresh:** close the app and delete `data/calmora.db`.
- **Look inside:** open `data/calmora.db` with *DB Browser for SQLite* or a VS Code SQLite extension (close the app first).
- **Older builds** kept the data in `~/.calmora` (your user folder). The first time this version starts, it **copies** that database and the pictures into `data/` and leaves the old folder untouched.
- **Somewhere else** (e.g. a USB demo): set `CALMORA_DATA_DIR` (whole folder) or `CALMORA_DB` (just the database).

### GitHub and sharing with another developer

`data/` is in `.gitignore`, so **your database is never uploaded**. It contains password hashes, journal entries, moods and chats, which should not be public, even for test accounts. Only `data/README.md` is committed, so the folder exists after cloning.

Another developer just clones the repository and runs `python main.py`. Their own `data/calmora.db` is created with the same demo accounts and sample content, so they can test everything straight away.

To give someone **your exact data** (for example to reproduce a bug), send them the `data` folder privately (zip it) and they put it in their project folder. Don't commit it.

## Fonts

Headings use **Fraunces** and everything else uses **Inter**, as in the Figma. Both are free (SIL Open Font License, see `calmora/assets/fonts/OFL-*.txt`) and are bundled in `calmora/assets/fonts`.

- **Windows / Linux:** loaded automatically when the app starts. Nothing to install.
- **macOS:** CustomTkinter can't load bundled fonts there. Double-click each `.ttf` in `calmora/assets/fonts` and press *Install*. Until then, Georgia and Helvetica Neue are used.

To change fonts or weights, see the top of `calmora/gui/theme.py` (`SERIF`, `SANS`, `BOLD_MEANS`). `tools/make_static_fonts.py` rebuilds the font files from the Google Fonts originals.

## Demo logins (created on first run)

| Role | Email | Password |
|---|---|---|
| User | demo@calmora.app | Calmora#Demo1 |
| Professional (Dr Amara Okafor) | amara@calmora.app | Calmora#Pro1 |
| Professional (Daniel Hughes) | daniel@calmora.app | Calmora#Pro1 |
| Admin | admin@calmora.app | Calmora#Admin1 |

The other two counsellors (priya@ and sofia@) use the same professional password.

**What each role sees.** Users get all the personal features. Professionals and admins
are *work* accounts: a professional sees **My sessions** (their appointments, notes,
suggested resources and the help queue), an admin sees **Admin** (accounts, counsellor
profiles, all appointments, the help queue) and **Content** (News articles with their
pictures, and Resources),
and both can read News and Resources and change their settings. The backend enforces
this too (`calmora/core/permissions.py`), not just the sidebar.

**Making staff accounts.** Sign-up always creates a normal user. An admin creates
professional and admin accounts with **+ Create account** on the Admin page (or changes
an existing account's role). A new professional appears in Select Doctor straight away,
working Monday to Friday, 09:00 to 17:00.
**Change or delete these accounts before any real use.** You can also create your own account from the Sign Up screen.

## Developing faster (auto login + auto restart)

    python dev.py                    opens the app logged in as the demo user, on the page you
                                     were last on, and RESTARTS it by itself whenever you save
                                     a .py file - no Ctrl+C, no typing the login again
    python dev.py --as admin         same, as the admin (or --as pro for Dr Amara)
    python dev.py --page goals       start on a particular page

    python main.py --dev             auto login + last page, without the auto restart

If the app crashes, `dev.py` leaves the error on screen and waits: fix the code, save,
and it starts again. Close the window to stop, or press Ctrl+C in the command window
(which now closes quietly instead of printing a traceback).

`--dev` logs in through the normal login with the demo passwords, so it stops working
once the demo accounts are removed before launch (see the checklist below).

## Running the tests

```bash
python -m unittest discover -s tests -t tests -v
```

There are 250 automated tests (about 15 seconds). The full test plan, including the
manual checks, is in the shared document "Calmora - Full Test Guide".

| File | Tests | What it checks |
|---|---|---|
| `test_handover_audit.py` | 20 | One test per handover requirement, end to end (accounts, survey, mood, goals, journal, TheraBot, booking, news/resources, emergency, roles, restart, speed) |
| `test_structures.py` | 24 | Stack, queue, linked list, merge sort, resource tree and streak, each with normal, boundary and invalid cases |
| `test_accounts.py` | 22 | Hashing, validation rules, sign up and log in, lockout after 5 wrong passwords, profile, roles (test B2.1, J1.1) |
| `test_features.py` | 29 | Mood (E2.1), goals and the queue, survey, journal privacy (H2.1), TheraBot help route (C3.1), news, resources, emergency, feelings |
| `test_booking.py` | 11 | The interval-overlap clash rule, booking rules, reschedule and cancel (F2.1, F3.1), who may write and read notes |
| `test_landbot.py` | 31 | The Landbot connection against a fake Landbot server: sending, retries, wrong token, webhook security, duplicate replies, choice buttons and reply order |
| `test_persistence.py` | 5 | Data survives a restart; 100 accounts and 1,000 records in under 2 seconds; the data folder |
| `test_portfolio_requirements.py` | 37 | The NEA Portfolio requirements added after the portfolio check: TheraBot safety check and support flags (FR09, C3), content management (FR21, J2), the goal ring and graph (FR17, G3), counsellor ratings, suggested resources (F4), counsellor profiles, article pictures, journal formatting (H3), database upgrade, and the K1 / K5 scalability check |
| `test_gui_smoke.py` | 63 | Builds every screen for every role and presses every button; a full journey (sign up → log in → mood → goal → journal → survey → booking → log out → log in); resize and zoom; handlers called without an event; the new screens above |
| `test_name_clashes.py` | 3 | No screen class overwrites a CustomTkinter internal or a BasePage helper |
| `test_envfile.py` | 5 | The `.env` file: reading it, real environment variables win, never uploaded or zipped, the review zip refuses a leaked token |

**Scalability evidence for K1 / K5 on the test device:** `python tools/scalability_check.py`
makes a temporary database (your real data is not touched) with 100 synthetic accounts and
3,000+ records, times every common action and prints a PASS/FAIL table for the Testing section.

`test_gui_smoke.py` uses `tests/gui_stub.py`, a strict stand-in for CustomTkinter, so it runs without a screen.
It rejects any widget option the real CustomTkinter would reject, and any mixing of `pack()` and `grid()` in one container.
It **cannot** judge how the screens *look*. That still needs checking by eye on a real Mac and a real Windows PC.

## Project layout

```
main.py                    start the app (--dev for auto login, see above)
.env.example               the format for .env, where the Landbot token and secret are kept (copy it to .env)
dev.py                     development runner: restarts the app when you save a file
calmora/
  config.py                all settings and paths in one place (Landbot settings come from .env / environment variables)
  devmode.py               --dev helpers: demo auto login, remember the last page
  core/                    NO user-interface code - fully testable
    landbot.py             TheraBot <-> Landbot APIchat: send, retries, webhook server, JSON parsing
    database.py            SQLite connection + every table (with comments on each)
    seed_data.py           first-run data: questions, counsellors, articles, links, helplines, demo logins
    security.py            PBKDF2 password hashing + validation (regular expressions)
    safety.py              TheraBot's safety check for concerning messages (support flow + support flags)
    rich_text.py           journal bold / italic / underline as character ranges
    structures.py          Stack, Queue, linked list, merge sort, tree, streak
    permissions.py         roles, Session, require() access checks
    countries.py           dialling codes + live search
    services/              business logic - one class per feature
  gui/                     CustomTkinter screens
    app.py                 AppController (the one window), router, sidebar, SOS
    theme.py               Figma colours + fonts (light and dark)
    widgets.py             reusable cards, buttons, fields, date picker, charts
    layout.py              Figma page building blocks: card rows, 46 px buttons, hero card, sizes
    pages/                 one file per Figma screen group
data/                      EVERYTHING the app saves: calmora.db, avatars/, error.log (not uploaded to GitHub)
tests/                     automated tests
tools/                     developer tools (font rebuild, diagnose_lists.py, scalability_check.py)
legacy_prototype/          the original prototype files, kept for reference only (not run; some no longer run as they are)
```

## Before launch: things to check

1. **Emergency numbers.** These are marked "needs verification", as in the Figma. Check every number in `core/seed_data.py`, then set `verified = 1` in the `emergency_contacts` table.
2. **Counsellor profiles** are samples. Replace them with real, verified details
   (Admin → **Edit profile** on a professional's row).
3. **Resource links and articles** open trusted UK sites (NHS, Mind and others). Confirm they are still
   the pages you want - the admin can change them on the **Content** page.
4. **TheraBot's safety phrases** (`calmora/core/safety.py`, `URGENT_PHRASES` and `CONCERN_PHRASES`)
   should be reviewed by a qualified professional. They decide when TheraBot shows emergency help
   and raises a support flag for staff instead of continuing the guided chat.
5. **TheraBot** needs Landbot's **Professional** plan for real use (API chat is not on the Free or
   Starter plans), and a permanent public address for the webhook instead of a quick tunnel
   (see below). **Never put the token in the code or on GitHub.**

## Connecting TheraBot to Landbot

TheraBot is a **guided chatbot with no AI**: the conversation (welcome, disclaimer,
"How are you feeling?", calming tips, talk to someone...) is built in Landbot with
buttons, and Calmora shows it natively in the TheraBot screen. The flow is written
out block by block in the shared document "TheraBot conversation script".

Without Landbot, TheraBot shows **Offline** and replies with an honest "not
connected" message and the help route. It never gives made-up advice.

### How it works

```
Calmora --POST https://chat.landbot.io/v1/send/<chat token>/-->  Landbot
Calmora <--POST https://<public address>/landbot/<secret>--------  Landbot (TheraBot's reply)
```

- `calmora/core/landbot.py` sends messages (with retries), runs the small webhook
  server that receives replies, and reads Landbot's JSON.
- `calmora/core/services/chat_service.py` keeps the chats, matches each reply to its
  chat, puts a burst of reply bubbles back in Landbot's order, and turns Landbot's
  choice buttons into buttons in the app (a click sends that button's payload, so
  Landbot follows the right arrow).
- `calmora/core/safety.py` checks every **typed** message first. A worrying message
  is not sent to Landbot: TheraBot shows emergency help instead and, for an urgent
  one, puts a support flag in the staff follow-up queue (see *Before launch*).
- Each chat is its own Landbot "customer". Only the message text is sent (no names or emails).

### Setting it up (Windows)

1. **Landbot account and plan.** API chat needs the **Professional** plan. A new account
   gets a 14-day trial of it, which is enough to build and test.
2. **Build the bot** in Landbot as an *API* bot called TheraBot, following
   "TheraBot conversation script" (every Buttons block's own arrows must be connected).
3. **API channel.** In Landbot: Channels → API → create a channel, link it to TheraBot,
   and copy its **Auth Token**.
4. **Webhook secret** - any long random text:
   `python -c "import secrets; print(secrets.token_urlsafe(24))"`
5. **Put the token and secret in a `.env` file** (the easiest way). In the Calmora folder,
   copy `.env.example`, name the copy `.env`, and fill in the two values:
   ```
   LANDBOT_TOKEN=paste-the-auth-token
   LANDBOT_WEBHOOK_SECRET=paste-the-secret
   ```
   `.env` is in `.gitignore` (never uploaded) and the review zip leaves it out, so it stays
   on your computer. No quotes or spaces are needed. With `python main.py --info` Calmora prints
   `Settings from .env: LANDBOT_TOKEN, LANDBOT_WEBHOOK_SECRET` (names only, never the values).

   *Or* use real environment variables instead - they take priority over `.env`:
   `setx LANDBOT_TOKEN "..."` and `setx LANDBOT_WEBHOOK_SECRET "..."` on Windows (then open a new
   command window), or `export ...` lines in `~/.zshrc` on macOS.
6. **Public address for replies.** The webhook listens only on this computer
   (`http://127.0.0.1:8765`). Install cloudflared once
   (`winget install --id Cloudflare.cloudflared`, or `brew install cloudflared` on macOS), then
   in a second command window keep this running:
   ```
   cloudflared tunnel --url http://127.0.0.1:8765
   ```
   It prints an address like `https://something.trycloudflare.com`.
7. **Hook URL.** In the Landbot API channel, set the Hook URL to
   `https://something.trycloudflare.com/landbot/<your secret>` and save.
8. **Start Calmora** with `python main.py --info`. It shows `Landbot token: ...XXXX` - the last 4 characters
   must match the Auth Token in Landbot. The TheraBot screen should say **Connected to Landbot**.
   `http://127.0.0.1:8765/health` in a browser shows whether the webhook is running.
9. **Test:** + New chat → send `hello` → the welcome, the disclaimer and "What would you like
   to do?" with buttons, in that order → click a button and the guided flow carries on.

**A quick tunnel gets a new address every time cloudflared starts** - paste the new one into
the Hook URL each time. For real use, a named Cloudflare tunnel or a hosted server gives a
permanent address.

### If it doesn't work

| What you see | What it means / what to do |
|---|---|
| **Offline · Landbot not connected yet** | No token found: check `.env` is in the Calmora folder (named exactly `.env`, not `.env.txt`), or open a NEW window after `setx` |
| **Landbot set up, but replies can't arrive** | The webhook couldn't start: `LANDBOT_WEBHOOK_SECRET` missing, or port 8765 in use (`LANDBOT_WEBHOOK_PORT` changes it) |
| Message sent, but no reply (after 30 s: "TheraBot hasn't replied yet") | The tunnel isn't running, or the Hook URL is old or has the wrong secret |
| "TheraBot isn't set up correctly" | The token was refused - check the last 4 characters; the terminal shows a `[TheraBot] ...` line with Landbot's answer |
| A choice button gives "Thanks for writing that..." | In Landbot, that button's own arrow isn't connected (it fell through to "Any of the above") |

Other settings (environment variables): `LANDBOT_WEBHOOK_PORT` (default 8765), `LANDBOT_API_URL`.
The reply wait time is `LANDBOT_REPLY_WAIT_SECONDS` in `calmora/config.py`.

**Option A (simplest demo, not used):** publish a normal Landbot web bot, copy its Share link
and set `LANDBOT_SHARE_URL`. An "Open in browser" button appears. It opens outside the app,
so it isn't the built-in integration.

## Sharing the project for review

From the project folder run:

```
python tools/make_review_zip.py
```

It makes `Calmora_review_<date>.zip` next to the project folder with the code, tests, tools,
README files and requirements, and leaves out everything private or generated: your
`data/` folder (database, profile pictures, logs), `.venv`, `__pycache__`, `.env` and editor
folders. It also refuses to build the zip if your Landbot token or webhook secret appears in
any file. The reviewer unzips it and follows *Setup* above; their own database and demo
accounts are created on the first run.

## Not built yet (optional / stretch)

- **Optional tools:** Music, Pomodoro, Games, Worry Time, Sprint Tool and the Exposure Hierarchy. The "Focus & calm" page lists them as coming soon.
- **Journal "Font" and "Link" buttons** from the Figma toolbar: B / I / U, undo and redo are built;
  one calm font is used everywhere, and links are kept to the checked Resources page.

# data/

Calmora saves everything here (created automatically on first run):

- `calmora.db` - the SQLite database
- `avatars/` - copies of uploaded profile pictures
- `error.log` - unexpected errors (only after one happens)
- `dev_last_page.json` - the page `python main.py --dev` reopens

Everything in this folder except this README is ignored by Git (see `.gitignore`),
because the database holds password hashes, journal entries, moods and chats.
Delete `calmora.db` (with the app closed) to start again with fresh demo data.

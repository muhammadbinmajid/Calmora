"""
seed_data.py - Reference data inserted the first time the app runs
==================================================================

WHAT IS SEEDED (only if the table is empty, so your own data is never overwritten)
    * survey questions           (original wording - not a clinical questionnaire)
    * 4 sample counsellors + their professional logins
    * 1 admin login and 1 demo user login (for testing and demonstration)
    * News/Blog articles          (titles from the Figma, original text)
    * Resources tree              (categories from the Figma -> approved links)
    * Emergency contacts per region (marked UNVERIFIED - check before launch)

DEMO ACCOUNTS (change or delete these before real use - see README)
    admin@calmora.app      Calmora#Admin1    role: admin
    amara@calmora.app      Calmora#Pro1      role: professional (Dr Amara Okafor)
    demo@calmora.app       Calmora#Demo1     role: user

Counsellor profiles are SAMPLES (as the Figma says: "Sample profile - add
verified details before launch").
"""

from calmora.core.security import hash_password

SURVEY_QUESTIONS = [
    "There is someone I can talk to when something is on my mind.",
    "I have been sleeping well enough to get through my days.",
    "I have felt able to cope with the things I needed to do.",
    "I have had energy for the things I enjoy.",
    "I have felt relaxed for at least part of most days.",
    "I have felt good about myself.",
    "I have felt connected to the people around me.",
    "I have been able to concentrate when I needed to.",
]

# (name, title, qualification, years, specialty, bio, start, end, days, login email, username)
PROFESSIONALS = [
    ("Dr Amara Okafor", "Counselling Psychologist", "DCounsPsych, HCPC registered", 12,
     "Anxiety and stress", "Warm, practical support for anxiety, stress and life changes.",
     "09:00", "17:00", "0,1,2,3,4", "amara@calmora.app", "amara.okafor"),
    ("Daniel Hughes", "Student Wellbeing Counsellor", "MSc Counselling, BACP member", 7,
     "Exam stress and study balance", "Helps students build routines and manage pressure.",
     "10:00", "18:00", "0,1,2,3", "daniel@calmora.app", "daniel.hughes"),
    ("Dr Priya Raman", "Clinical Psychologist", "DClinPsy", 15,
     "Low mood and self-esteem", "Gentle, evidence-based sessions focused on small steps.",
     "09:00", "15:00", "1,2,3,4", "priya@calmora.app", "priya.raman"),
    ("Sofia Martinez", "Integrative Therapist", "PGDip Integrative Therapy", 5,
     "Loneliness and relationships", "A calm space to talk about connection and relationships.",
     "12:00", "20:00", "0,2,4,5", "sofia@calmora.app", "sofia.martinez"),
]

ARTICLES = [
    ("Make space for a slower morning", "Well-being", "2026-11-28", 4,
     "How a calmer start can change the shape of the whole day.",
     "Some days begin before we feel ready. A slower morning is not about waking up earlier - "
     "it is about giving yourself a few minutes that belong only to you.\n\n"
     "Start small. Choose one gentle moment you can repeat: a glass of water by the window, "
     "three slow breaths before checking your phone, or writing one line in your journal.\n\n"
     "Small, repeatable habits are easier to keep than big changes. Notice how you feel after a "
     "week, and adjust what works for you."),
    ("A moment to put pen to paper", "Journaling", "2026-11-20", 3,
     "Why writing things down can make them feel lighter.",
     "Writing gives worries a place to go. When thoughts stay in our heads they can loop; on paper "
     "they slow down and become easier to look at.\n\nThere is no right way to journal. Try finishing "
     "the sentence 'Right now I feel...' and keep going for two minutes."),
    ("Finding calm in the everyday", "Mindfulness", "2026-11-12", 4,
     "Mindfulness does not need a mat or an hour - just attention.",
     "Mindfulness simply means noticing what is happening right now, without judging it. You can "
     "practise while washing up, walking or waiting for a bus.\n\nPick one everyday activity and give "
     "it your full attention for one minute: the sounds, the textures, your breathing."),
    ("Small steps toward feeling grounded", "Coping skills", "2026-11-05", 3,
     "A simple grounding exercise for overwhelming moments.",
     "When feelings get big, grounding brings attention back to the present. One popular method is "
     "5-4-3-2-1: name five things you can see, four you can touch, three you can hear, two you can "
     "smell and one you can taste.\n\nIt will not solve everything, but it can create enough space to "
     "decide what to do next."),
    ("The value of a daily check-in", "Mood", "2026-10-29", 3,
     "Tracking your mood helps you notice patterns over time.",
     "A daily check-in takes seconds but builds a picture over weeks. You might notice that sleep, "
     "exercise or certain days of the week affect how you feel.\n\nThe goal is noticing, not judging. "
     "All feelings are welcome in your tracker."),
    ("Let yourself take a break", "Rest", "2026-10-21", 3,
     "Rest is part of progress, not the opposite of it.",
     "Breaks help the brain recover and focus. Short, planned pauses during study or work can make "
     "the time you do spend more effective.\n\nTry working for 25 minutes and resting for 5. During the "
     "break, move away from your screen."),
    ("Understanding your feelings", "Emotions", "2026-10-14", 5,
     "Naming an emotion can make it easier to manage.",
     "Researchers sometimes call it 'name it to tame it': putting a feeling into words can reduce its "
     "intensity. Instead of 'I feel bad', try 'I feel disappointed' or 'I feel nervous'.\n\nThe Home page "
     "lists common feelings - choose the one that fits best and read the self-care ideas."),
    ("A gentler way to build habits", "Goals", "2026-10-06", 4,
     "Tiny goals are easier to start and easier to keep.",
     "Big goals can feel overwhelming. Breaking them into tiny, specific tasks makes starting easier: "
     "'read one page' instead of 'read more'.\n\nUse Goal Tracking to set a small task with a deadline, "
     "and let the streak remind you how far you have come."),
    ("Connection starts with a conversation", "Relationships", "2026-09-30", 4,
     "Reaching out can feel hard - here are some easy openings.",
     "Feeling lonely is common, and it is not a sign that something is wrong with you. Often, connection "
     "starts with a small message: 'Thinking of you - how's your week going?'\n\nIf you would like to talk "
     "to a professional, you can book a session from Appointment Booking."),
    ("Sleep, screens and switching off", "Sleep", "2026-09-22", 4,
     "Simple changes to your evening that can help you rest.",
     "Bright screens and busy thoughts can keep us awake. A short wind-down routine signals to your body "
     "that it is time to rest.\n\nTry putting your phone away 30 minutes before bed and writing tomorrow's "
     "to-do list so your mind can let go of it."),
]

# Resources tree: (category, description, [(topic, description, url), ...])
RESOURCES = [
    ("Did you know!", "Quick facts and practical ideas", [
        ("Myth busters", "Common myths about mental health, answered",
         "https://www.mind.org.uk/information-support/"),
        ("Panic attack hacks", "What panic feels like and how to ride it out",
         "https://www.nhs.uk/mental-health/conditions/panic-disorder/"),
        ("Grounding techniques", "Breathing exercises for stress",
         "https://www.nhs.uk/mental-health/self-help/guides-tools-and-activities/breathing-exercises-for-stress/"),
        ("Communication ideas", "Starting conversations about how you feel",
         "https://www.youngminds.org.uk/"),
        ("Study hacks", "Coping with exam and study stress",
         "https://www.nhs.uk/every-mind-matters/"),
    ]),
    ("Videos", "Watch and listen", [
        ("5 min masterclass", "Short expert tips for everyday well-being",
         "https://www.nhs.uk/every-mind-matters/"),
        ("Sign language guides", "Mental health information in BSL",
         "https://signhealth.org.uk/"),
        ("Podcasts", "NHS mental well-being audio guides",
         "https://www.nhs.uk/mental-health/self-help/guides-tools-and-activities/mental-wellbeing-audio-guides/"),
        ("Guided meditation", "An introduction to mindfulness",
         "https://www.nhs.uk/mental-health/self-help/tips-and-support/mindfulness/"),
    ]),
    ("Books and Sheets", "Read, print and fill in", [
        ("Digital cheatsheets", "Self-help guides and tools",
         "https://www.nhs.uk/mental-health/self-help/"),
        ("Book lists", "Reading Well books on prescription",
         "https://reading-well.org.uk/"),
        ("Worksheets", "Printable self-help worksheets",
         "https://www.getselfhelp.co.uk/"),
    ]),
]

# (region, label, number, description, kind, url) - ALL unverified until checked.
EMERGENCY_CONTACTS = [
    ("UK", "Emergency services", "999", "If you or someone else is in immediate danger.", "emergency", ""),
    ("UK", "NHS 111 (option 2)", "111", "Urgent mental health help, 24/7.", "helpline", "https://111.nhs.uk/"),
    ("UK", "Samaritans", "116 123", "Free, any time, for anyone who is struggling.", "helpline",
     "https://www.samaritans.org/"),
    ("UK", "Shout", "Text SHOUT to 85258", "Free 24/7 text support.", "text", "https://giveusashout.org/"),
    ("US", "Emergency services", "911", "If you or someone else is in immediate danger.", "emergency", ""),
    ("US", "988 Suicide & Crisis Lifeline", "Call or text 988", "Free, confidential, 24/7.", "helpline",
     "https://988lifeline.org/"),
    ("Pakistan", "Rescue", "1122", "Emergency rescue and ambulance service.", "emergency", ""),
    ("Pakistan", "Police", "15", "If you or someone else is in immediate danger.", "emergency", ""),
    ("International", "Find a helpline", "findahelpline.com", "Free helplines in many countries.", "helpline",
     "https://findahelpline.com/"),
]

DEMO_USERS = [
    # (username, email, first, last, password, role)
    ("admin", "admin@calmora.app", "Calmora", "Admin", "Calmora#Admin1", "admin"),
    ("demo.user", "demo@calmora.app", "Demo", "User", "Calmora#Demo1", "user"),
]
PRO_PASSWORD = "Calmora#Pro1"


def _insert_user(db, username, email, first, last, password, role, iterations):
    user_id = db.conn.execute(
        "INSERT INTO users (username, email, first_name, last_name, date_of_birth, password_hash, role) "
        "VALUES (?, ?, ?, ?, '1990-01-01', ?, ?)",
        (username, email, first, last, hash_password(password, iterations=iterations), role)).lastrowid
    db.conn.execute("INSERT INTO profiles (user_id) VALUES (?)", (user_id,))
    return user_id


def seed_if_empty(db, iterations=None):
    """Insert each group of reference data only if its table is still empty."""
    with db.conn:
        if not db.scalar("SELECT COUNT(*) FROM survey_questions", default=0):
            db.conn.executemany("INSERT INTO survey_questions (position, text) VALUES (?, ?)",
                                [(i, text) for i, text in enumerate(SURVEY_QUESTIONS, start=1)])

        if not db.scalar("SELECT COUNT(*) FROM users", default=0):
            for username, email, first, last, password, role in DEMO_USERS:
                _insert_user(db, username, email, first, last, password, role, iterations)

        if not db.scalar("SELECT COUNT(*) FROM professionals", default=0):
            for (name, title, qual, years, specialty, bio, start, end, days, email, username) in PROFESSIONALS:
                first, last = name.replace("Dr ", "").split(" ", 1)
                existing = db.scalar("SELECT id FROM users WHERE email = ?", (email,))
                user_id = existing or _insert_user(db, username, email, first, last, PRO_PASSWORD,
                                                   "professional", iterations)
                db.conn.execute(
                    "INSERT INTO professionals (user_id, name, title, qualification, experience_years, "
                    "specialty, bio, work_start, work_end, work_days) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (user_id, name, title, qual, years, specialty, bio, start, end, days))

        if not db.scalar("SELECT COUNT(*) FROM articles", default=0):
            db.conn.executemany(
                "INSERT INTO articles (title, category, published_on, read_minutes, summary, body) "
                "VALUES (?, ?, ?, ?, ?, ?)", ARTICLES)

        if not db.scalar("SELECT COUNT(*) FROM resources", default=0):
            for position, (category, description, topics) in enumerate(RESOURCES):
                parent_id = db.conn.execute(
                    "INSERT INTO resources (parent_id, name, description, position) VALUES (NULL, ?, ?, ?)",
                    (category, description, position)).lastrowid
                db.conn.executemany(
                    "INSERT INTO resources (parent_id, name, description, url, position) VALUES (?, ?, ?, ?, ?)",
                    [(parent_id, name, desc, url, i) for i, (name, desc, url) in enumerate(topics)])

        if not db.scalar("SELECT COUNT(*) FROM emergency_contacts", default=0):
            db.conn.executemany(
                "INSERT INTO emergency_contacts (region, label, number, description, kind, url, position) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                [(*row, i) for i, row in enumerate(EMERGENCY_CONTACTS)])

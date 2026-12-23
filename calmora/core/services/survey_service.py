"""
survey_service.py - Well-being survey: questions, answers, history summaries
============================================================================

FEATURE: Mental Health Survey   (Figma: Survey overview + Survey Questions)
A-LEVEL CONCEPTS: iteration, selection, SQL aggregate functions

FLOW
    1. get_questions() loads the active questions in order.
    2. The user answers each on a 1-4 scale (Strongly disagree ... Strongly agree).
    3. submit() REJECTS the form if any question is unanswered (iteration +
       selection over every question), then stores one submission row and one
       answer row per question in a single transaction.
    4. history_summary() uses COUNT, AVG, MIN, MAX and GROUP BY to describe
       patterns over time.

IMPORTANT - NOT A DIAGNOSIS
    Scores are turned into gentle "reflections", never a medical label.
    Every reflection says so and points to support. (Figma: "This survey is a
    starting point, not a diagnosis.")
"""

from calmora.core.permissions import NotFound, ValidationError, require
from calmora.core.services import BaseService

SCALE = {1: "Strongly disagree", 2: "Disagree", 3: "Agree", 4: "Strongly agree"}

# Reflection bands by percentage of the maximum score (checked top-down).
REFLECTIONS = [
    (75, "Things seem to be going fairly well right now. Keep doing what helps you."),
    (50, "A mixed picture - some things are going well and some feel harder."),
    (0, "It looks like things may feel heavy at the moment. You deserve support - "
        "consider talking to someone you trust or booking a counsellor."),
]
DISCLAIMER = "This is a reflection to help you notice patterns. It is not a diagnosis."


def reflection_for(percent):
    """Pick the first band whose threshold the percentage reaches (selection)."""
    for threshold, text in REFLECTIONS:
        if percent >= threshold:
            return text
    return REFLECTIONS[-1][1]


class SurveyService(BaseService):

    def get_questions(self):
        """Active questions in display order: list of dicts {id, position, text}."""
        return [dict(r) for r in self.db.query(
            "SELECT id, position, text FROM survey_questions WHERE active = 1 ORDER BY position")]

    def submit(self, session, answers):
        """
        answers : dict {question_id: value 1-4}
        Returns (submission_id, percent).
        Raises ValidationError listing the numbers of any unanswered questions.
        """
        require(session, "survey.use")
        questions = self.get_questions()
        if not questions:
            raise ValidationError({"form": "There are no survey questions available."})

        # Iterate over every question; collect any that are missing or out of range.
        missing = []
        for number, question in enumerate(questions, start=1):
            value = answers.get(question["id"])
            if value not in SCALE:
                missing.append(str(number))
        if missing:
            raise ValidationError({"form": "Please answer every question. Missing: " + ", ".join(missing)})

        total = sum(answers[q["id"]] for q in questions)
        maximum = len(questions) * max(SCALE)
        with self.db.conn:
            submission_id = self.db.conn.execute(
                "INSERT INTO survey_submissions (user_id, submitted_at, total_score, max_score) "
                "VALUES (?, ?, ?, ?)",
                (session.user_id, self.now_text(), total, maximum)).lastrowid
            self.db.conn.executemany(
                "INSERT INTO survey_answers (submission_id, question_id, value) VALUES (?, ?, ?)",
                [(submission_id, q["id"], answers[q["id"]]) for q in questions])
        return submission_id, round(total / maximum * 100)

    def get_result(self, session, submission_id):
        """One submission with its percentage, reflection and per-question answers."""
        require(session, "survey.use")
        row = self.db.query_one(
            "SELECT * FROM survey_submissions WHERE id = ? AND user_id = ?",
            (submission_id, session.user_id))
        if row is None:
            raise NotFound("Survey result not found.")
        percent = round(row["total_score"] / row["max_score"] * 100)
        answers = [dict(r) for r in self.db.query(
            "SELECT q.position, q.text, a.value FROM survey_answers a "
            "JOIN survey_questions q ON q.id = a.question_id "
            "WHERE a.submission_id = ? ORDER BY q.position", (submission_id,))]
        return {"id": row["id"], "submitted_at": row["submitted_at"], "percent": percent,
                "reflection": reflection_for(percent), "disclaimer": DISCLAIMER, "answers": answers}

    def history_summary(self, session):
        """
        Aggregate view of all of the user's submissions:
          count, average %, best %, lowest %   (COUNT / AVG / MAX / MIN)
          by_month: list of (YYYY-MM, count, average %)   (GROUP BY month)
          recent:   last 10 submissions with their %
          lowest_questions: the 3 statements with the lowest average answer
        """
        require(session, "survey.use")
        overall = self.db.query_one(
            """SELECT COUNT(*) AS taken,
                      AVG(total_score * 100.0 / max_score) AS average,
                      MAX(total_score * 100.0 / max_score) AS best,
                      MIN(total_score * 100.0 / max_score) AS lowest
               FROM survey_submissions WHERE user_id = ?""", (session.user_id,))
        by_month = [(r["month"], r["taken"], round(r["average"])) for r in self.db.query(
            """SELECT strftime('%Y-%m', submitted_at) AS month, COUNT(*) AS taken,
                      AVG(total_score * 100.0 / max_score) AS average
               FROM survey_submissions WHERE user_id = ?
               GROUP BY month ORDER BY month""", (session.user_id,))]
        recent = [{"id": r["id"], "submitted_at": r["submitted_at"],
                   "percent": round(r["total_score"] * 100 / r["max_score"])}
                  for r in self.db.query(
                      "SELECT * FROM survey_submissions WHERE user_id = ? "
                      "ORDER BY submitted_at DESC, id DESC LIMIT 10", (session.user_id,))]
        lowest_questions = [(r["text"], round(r["average"], 1)) for r in self.db.query(
            """SELECT q.text, AVG(a.value) AS average
               FROM survey_answers a
               JOIN survey_submissions s ON s.id = a.submission_id
               JOIN survey_questions q ON q.id = a.question_id
               WHERE s.user_id = ?
               GROUP BY q.id ORDER BY average ASC, q.position LIMIT 3""", (session.user_id,))]
        taken = overall["taken"]
        return {
            "taken": taken,
            "average": round(overall["average"]) if taken else None,
            "best": round(overall["best"]) if taken else None,
            "lowest": round(overall["lowest"]) if taken else None,
            "by_month": by_month,
            "recent": recent,
            "lowest_questions": lowest_questions,
        }

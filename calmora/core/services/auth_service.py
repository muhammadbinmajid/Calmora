"""
auth_service.py - Accounts: sign up, log in, profile, password, roles
=====================================================================

FEATURE: Login + Sign up + Settings/Profile   (Figma: Sign Up, Login, Settings)
A-LEVEL CONCEPTS: validation, hashing, parameterised SQL, conditional access

SIGN-UP FLOW (register)
    1. validate_registration() checks every field (presence, length, format, range)
    2. uniqueness check: is the email or username already used?
    3. hash_password() makes a salted PBKDF2 hash
    4. INSERT the user + an empty profile row in ONE transaction

LOG-IN FLOW (login)
    1. basic format checks (email looks like an email, password not blank)
    2. find the user by email (parameterised query)
    3. if the account is locked (too many wrong passwords) -> refuse
    4. verify_password(); on failure add 1 to failed_logins (lock at 5)
    5. on success reset failed_logins and return a Session object
    The SAME message is shown for "no such email" and "wrong password" so an
    attacker cannot discover which emails are registered.
"""

from datetime import datetime, timedelta

from calmora import config
from calmora.core.permissions import (ROLES, NotFound, PermissionDenied, Session,
                                      ValidationError, require)
from calmora.core.security import (GENDERS, Validator, hash_password, validate_registration,
                                   verify_password)
from calmora.core.services import BaseService

BAD_LOGIN = "Email or password is incorrect."
PET_AVATARS = ("🐱 Cat", "🐶 Dog", "🐰 Bunny", "🦊 Fox", "🐼 Panda", "🐢 Turtle", "🦉 Owl")
PROFILE_FIELDS = ("pronouns", "bio", "pet_avatar", "picture_path", "appearance",
                  "address", "country", "city", "region")


class AuthService(BaseService):

    # ------------------------------------------------------------------ sign up
    def register(self, data, role="user", iterations=None):
        """
        Create a new account.

        data : dict from the sign-up form (see security.validate_registration)
        role : 'user' for normal sign-ups (only seed_data/admin create others)
        Returns the new user's id. Raises ValidationError with field messages.
        """
        errors = validate_registration(data, today=self.today())

        # Stage 5 - uniqueness (needs the database, so it is done here).
        email = (data.get("email") or "").strip().lower()
        username = (data.get("username") or "").strip()
        if "email" not in errors and self.db.scalar(
                "SELECT 1 FROM users WHERE email = ?", (email,)):
            errors["email"] = "An account with this email already exists."
        if "username" not in errors and self.db.scalar(
                "SELECT 1 FROM users WHERE username = ?", (username,)):
            errors["username"] = "This username is taken. Please choose another."
        if role not in ROLES:
            errors["role"] = "Unknown role."
        if errors:
            raise ValidationError(errors)

        password_hash = hash_password(data["password"], iterations=iterations)
        phone = "".join(ch for ch in data.get("phone", "") if ch.isdigit())

        # Both inserts happen in ONE transaction: either both succeed or neither.
        with self.db.conn:
            cursor = self.db.conn.execute(
                """INSERT INTO users (username, email, first_name, last_name, phone_code,
                                      phone, date_of_birth, gender, password_hash, role, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (username, email, data["first_name"].strip(), data["last_name"].strip(),
                 data.get("phone_code", "+44"), phone, data["date_of_birth"].strip(),
                 data["gender"], password_hash, role, self.now_text()),
            )
            user_id = cursor.lastrowid
            self.db.conn.execute(
                "INSERT INTO profiles (user_id, region, country) VALUES (?, ?, ?)",
                (user_id, data.get("region", config.DEFAULT_REGION), data.get("country", "")),
            )
        return user_id

    # ------------------------------------------------------------------- log in
    def login(self, email, password):
        """Check credentials and return a Session, or raise ValidationError."""
        email = (email or "").strip().lower()
        error = Validator.email(email)
        if error:
            raise ValidationError({"email": error})
        if not password:
            raise ValidationError({"password": "Please enter your password."})

        user = self.db.query_one("SELECT * FROM users WHERE email = ?", (email,))
        if user is None:
            raise ValidationError({"form": BAD_LOGIN})

        now = self.clock()
        if user["locked_until"]:
            locked_until = datetime.strptime(user["locked_until"], "%Y-%m-%d %H:%M:%S")
            if now < locked_until:
                minutes = max(1, int((locked_until - now).total_seconds() // 60) + 1)
                raise ValidationError({"form": f"Too many attempts. Try again in {minutes} minute(s)."})

        if not verify_password(password, user["password_hash"]):
            failures = user["failed_logins"] + 1
            locked = None
            if failures >= config.MAX_FAILED_LOGINS:
                locked = (now + timedelta(minutes=config.LOCKOUT_MINUTES)).strftime("%Y-%m-%d %H:%M:%S")
                failures = 0                                  # start counting again after the lock
            self.db.execute("UPDATE users SET failed_logins = ?, locked_until = ? WHERE id = ?",
                            (failures, locked, user["id"]))
            raise ValidationError({"form": BAD_LOGIN})

        self.db.execute("UPDATE users SET failed_logins = 0, locked_until = NULL WHERE id = ?",
                        (user["id"],))
        return Session(user["id"], user["username"], user["first_name"], user["role"])

    # ------------------------------------------------------------------ profile
    def get_profile(self, session):
        """Return the user's account + profile details as one dict (never the hash)."""
        require(session, "profile.edit")
        row = self.db.query_one(
            """SELECT u.id, u.username, u.email, u.first_name, u.last_name, u.phone_code,
                      u.phone, u.date_of_birth, u.gender, u.role, u.created_at, p.*
               FROM users u JOIN profiles p ON p.user_id = u.id
               WHERE u.id = ?""",
            (session.user_id,),
        )
        if row is None:
            raise NotFound("Account not found.")
        return dict(row)

    def update_profile(self, session, data):
        """
        Save the Settings page. `data` may contain account fields (first_name,
        last_name, email, phone, phone_code, date_of_birth, gender) and profile
        fields (pronouns, bio, pet_avatar, ...). Each provided field is validated.
        Returns a NEW Session (first_name may have changed).
        """
        require(session, "profile.edit")
        errors = {}
        if "first_name" in data:
            errors["first_name"] = Validator.name(data["first_name"], "First name")
        if "last_name" in data:
            errors["last_name"] = Validator.name(data["last_name"], "Last name")
        if "email" in data:
            errors["email"] = Validator.email(data["email"])
            if not errors["email"] and self.db.scalar(
                    "SELECT 1 FROM users WHERE email = ? AND id <> ?",
                    (data["email"].strip().lower(), session.user_id)):
                errors["email"] = "Another account already uses this email."
        if "phone" in data:
            errors["phone"] = Validator.phone(data["phone"])
        if "phone_code" in data and not errors.get("phone"):
            errors["phone"] = Validator.phone_code(data["phone_code"])
        if "date_of_birth" in data:
            errors["date_of_birth"] = Validator.date_of_birth(data["date_of_birth"], self.today())
        if "gender" in data:
            errors["gender"] = Validator.gender(data["gender"])
        if data.get("appearance", "Light") not in ("Light", "Dark"):
            errors["appearance"] = "Appearance must be Light or Dark."
        if len(data.get("bio", "")) > 300:
            errors["bio"] = "Bio must be 300 characters or fewer."
        for field in ("pronouns", "address", "country", "city"):
            if len(data.get(field, "")) > 100:
                errors[field] = f"{field.title()} must be 100 characters or fewer."
        errors = {k: v for k, v in errors.items() if v}
        if errors:
            raise ValidationError(errors)

        account = {k: data[k].strip() for k in ("first_name", "last_name", "date_of_birth",
                                                 "gender", "phone_code") if k in data}
        if "email" in data:
            account["email"] = data["email"].strip().lower()
        if "phone" in data:
            account["phone"] = "".join(ch for ch in data["phone"] if ch.isdigit())
        profile = {k: str(data[k]).strip() for k in PROFILE_FIELDS if k in data}

        with self.db.conn:
            # Column names come from our own fixed tuples above (never from the
            # user), so building "col = ?" text here is safe; VALUES stay "?".
            if account:
                sets = ", ".join(f"{column} = ?" for column in account)
                self.db.conn.execute(f"UPDATE users SET {sets} WHERE id = ?",
                                     (*account.values(), session.user_id))
            if profile:
                sets = ", ".join(f"{column} = ?" for column in profile)
                self.db.conn.execute(f"UPDATE profiles SET {sets} WHERE user_id = ?",
                                     (*profile.values(), session.user_id))
        if "appearance" in profile:
            self.db.set_setting("appearance", profile["appearance"])
        return Session(session.user_id, session.username,
                       account.get("first_name", session.first_name), session.role)

    def set_appearance(self, session, mode):
        """
        Light / Dark, saved AT ONCE in the user's own profile (not only when they
        press Save), so it is theirs on every device and after a restart. Also
        stored as the app's last-used mode, so the Landing and Login pages open in
        the same theme next time the app starts.
        """
        require(session, "profile.edit")
        if mode not in ("Light", "Dark"):
            raise ValidationError({"appearance": "Appearance must be Light or Dark."})
        self.db.execute("UPDATE profiles SET appearance = ? WHERE user_id = ?", (mode, session.user_id))
        self.db.set_setting("appearance", mode)

    def change_password(self, session, old_password, new_password, iterations=None):
        """Old password must be correct; new one must pass the strength rules."""
        require(session, "profile.edit")
        stored = self.db.scalar("SELECT password_hash FROM users WHERE id = ?", (session.user_id,))
        if not verify_password(old_password or "", stored or ""):
            raise ValidationError({"old_password": "Your current password is incorrect."})
        error = Validator.password(new_password)
        if error:
            raise ValidationError({"new_password": error})
        if old_password == new_password:
            raise ValidationError({"new_password": "Choose a password you haven't used here before."})
        self.db.execute("UPDATE users SET password_hash = ? WHERE id = ?",
                        (hash_password(new_password, iterations=iterations), session.user_id))

    # ------------------------------------------------------------------- admin
    def list_users(self, session):
        """Admin only: every account (no password hashes) + counts per role."""
        require(session, "admin.users")
        users = [dict(r) for r in self.db.query(
            "SELECT id, username, email, first_name, last_name, role, created_at "
            "FROM users ORDER BY created_at DESC, id DESC")]
        # Aggregate SQL: how many accounts of each role.
        counts = {r["role"]: r["total"] for r in self.db.query(
            "SELECT role, COUNT(*) AS total FROM users GROUP BY role")}
        return users, counts

    def create_account(self, session, data, role, title="Counsellor", specialty="General support"):
        """
        Admin only: create an account of ANY role. (Normal sign-up always makes a
        'user'; this is how professional and admin accounts are made.)
        The same multi-stage validation as sign-up is used. A new professional
        also gets a counsellor profile, so users can book them straight away
        (Mon-Fri 09:00-17:00 until their real hours are set).
        Returns the new user's id.
        """
        require(session, "admin.users")
        user_id = self.register(data, role=role)
        if role == "professional":
            self._ensure_professional_profile(user_id, title, specialty)
        return user_id

    def _ensure_professional_profile(self, user_id, title="Counsellor", specialty="General support"):
        """Give a professional account a counsellor profile if it has none (bookable at once)."""
        if self.db.scalar("SELECT 1 FROM professionals WHERE user_id = ?", (user_id,)):
            return
        user = self.db.query_one("SELECT first_name, last_name FROM users WHERE id = ?", (user_id,))
        self.db.execute(
            "INSERT INTO professionals (user_id, name, title, qualification, experience_years, specialty, bio) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, f"{user['first_name']} {user['last_name']}", (title or "Counsellor").strip(),
             "To be added", 0, (specialty or "General support").strip(),
             "Profile details will be added soon."))

    def set_role(self, session, user_id, role):
        """
        Admin only: change someone's role. An admin cannot demote themselves.
        Making someone a professional also gives them a counsellor profile.
        """
        require(session, "admin.users")
        if role not in ROLES:
            raise ValidationError({"role": "Unknown role."})
        if user_id == session.user_id and role != "admin":
            raise PermissionDenied("You cannot remove your own admin role.")
        changed = self.db.execute("UPDATE users SET role = ? WHERE id = ?", (role, user_id)).rowcount
        if not changed:
            raise NotFound("User not found.")
        if role == "professional":
            self._ensure_professional_profile(user_id)

    @staticmethod
    def genders():
        return GENDERS

"""
security.py - Password hashing and input validation
====================================================

PART 1: PASSWORD HASHING (A-level concept: hashing)
-----------------------------------------------------
We never store a password. Instead we store a HASH of it.

A hash function turns any text into a fixed-length "fingerprint". It is one-way:
you cannot turn the fingerprint back into the password. At login we hash what
the user typed and compare the two fingerprints.

Why not a plain SHA-256 of the password?
  * Two users with the same password would have the same hash (easy to spot).
  * Attackers use pre-computed tables of common-password hashes ("rainbow tables").
  * SHA-256 is FAST, so an attacker can try billions of guesses per second.

What we do instead - PBKDF2-HMAC-SHA256 with a random salt:
  * SALT  = 16 random bytes made fresh for every password (secrets.token_bytes).
            Same password + different salt = completely different hash, so
            rainbow tables are useless and equal passwords are not visible.
  * PBKDF2 repeats the hash 200,000 times (config.PBKDF2_ITERATIONS). One login
            takes a fraction of a second for us, but makes billions of guesses
            impossibly slow for an attacker.

Stored format (one text column, everything needed to check it later):
    pbkdf2_sha256$200000$<salt in hex>$<hash in hex>

Pseudocode
    HASH_PASSWORD(password):
        salt <- 16 random bytes
        digest <- PBKDF2(SHA256, password, salt, 200000 rounds)
        RETURN "pbkdf2_sha256$200000$" + hex(salt) + "$" + hex(digest)

    VERIFY_PASSWORD(password, stored):
        split stored into algorithm, rounds, salt, expected
        IF the format is wrong RETURN False
        digest <- PBKDF2(SHA256, password, salt, rounds)
        RETURN constant_time_equal(digest, expected)

compare_digest() takes the same time whether the first or the last byte is
wrong, so an attacker cannot learn the hash by timing the comparison.

PART 2: VALIDATION (A-level concepts: regular expressions, multi-stage validation)
-----------------------------------------------------------------------------------
Validation happens in a fixed order for every field:
    1. presence  (is it blank?)
    2. length    (too short / too long?)
    3. format    (does it match the regular expression?)
    4. range     (e.g. date of birth not in the future, age >= 13)
    5. uniqueness(email/username not already used - checked in auth_service
                  because it needs the database)
Only the FIRST problem for each field is reported, so messages stay clear.

re.fullmatch() is used (not re.match) so the WHOLE string must fit the pattern;
"bob@mail.com<script>" is rejected instead of matching just the start.
"""

import hashlib
import hmac
import re
import secrets
from datetime import date, datetime

from calmora import config

ALGORITHM = "pbkdf2_sha256"

# ---------------------------------------------------------------------------
# Regular expressions (patterns kept from the original login.py / signup.py)
# ---------------------------------------------------------------------------
# Email: something@something.tld   e.g. ayesha.k@mail.co.uk
EMAIL_RE = r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"

# Password: at least one upper, one lower, one digit and one special character.
# Each (?=...) is a "lookahead": it checks the rule without using up characters.
# Length is checked separately so the user gets a specific message.
PASSWORD_RE = (
    r"^(?=.*[A-Z])"                                   # an uppercase letter
    r"(?=.*[a-z])"                                    # a lowercase letter
    r"(?=.*\d)"                                       # a digit
    r"(?=.*[!@#$%^&*()_+\-=\[\]{};':\"\\|,.<>/?~`])"  # a special character
    r".+$"
)

# Username: 3-20 letters, digits, dot, underscore or hyphen. Must start with a letter.
USERNAME_RE = r"^[A-Za-z][A-Za-z0-9._-]{2,19}$"

# Names: letters (any language), spaces, apostrophes and hyphens  e.g. O'Neil, Anne-Marie
NAME_RE = r"^[^\W\d_]+(?:[ '\-][^\W\d_]+)*$"

# Phone digits only (spaces removed first): 6-15 digits, the international maximum.
PHONE_RE = r"^\d{6,15}$"

DATE_FORMAT = "%Y-%m-%d"          # dates are stored as YYYY-MM-DD everywhere
GENDERS = ("Female", "Male", "Non-binary", "Other", "Prefer not to say")


# ===========================================================================
# PART 1 - hashing
# ===========================================================================
def hash_password(password, iterations=None, salt=None):
    """
    Turn a plain-text password into a salted PBKDF2 hash string.

    Inputs : password (str), optional iterations / salt (only the tests pass these)
    Output : str like 'pbkdf2_sha256$200000$9f2c...$4b1a...'
    """
    iterations = iterations or config.PBKDF2_ITERATIONS
    salt = salt if salt is not None else secrets.token_bytes(config.SALT_BYTES)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"{ALGORITHM}${iterations}${salt.hex()}${digest.hex()}"


def verify_password(password, stored):
    """
    Check a typed password against a stored hash string.

    Returns True only if they match. Any badly formed stored value returns
    False instead of crashing (defensive programming).
    """
    try:
        algorithm, iterations, salt_hex, expected_hex = stored.split("$")
        if algorithm != ALGORITHM:
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(expected_hex)
        iterations = int(iterations)
    except (ValueError, AttributeError):
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(digest, expected)     # constant-time comparison


# ===========================================================================
# PART 2 - single-field validators (each returns an error string or None)
# ===========================================================================
class Validator:
    """
    Groups the validation rules. Every method returns:
        None          -> the value is valid
        "message"     -> the first problem found, ready to show the user
    """

    @staticmethod
    def email(value):
        value = (value or "").strip()
        if not value:                                   # stage 1: presence
            return "Please enter your email address."
        if len(value) > 254:                            # stage 2: length
            return "Email address is too long."
        if re.fullmatch(EMAIL_RE, value) is None:       # stage 3: format
            return "Please enter a valid email address (e.g. name@example.com)."
        return None

    @staticmethod
    def password(value):
        value = value or ""
        if not value:
            return "Please enter a password."
        if len(value) < config.PASSWORD_MIN_LENGTH:
            return f"Password must be at least {config.PASSWORD_MIN_LENGTH} characters."
        if len(value) > config.PASSWORD_MAX_LENGTH:
            return f"Password must be at most {config.PASSWORD_MAX_LENGTH} characters."
        if re.fullmatch(PASSWORD_RE, value) is None:
            return ("Password must contain an uppercase letter, a lowercase letter, "
                    "a number and a special character.")
        return None

    @staticmethod
    def username(value):
        value = (value or "").strip()
        if not value:
            return "Please enter a username."
        if not 3 <= len(value) <= 20:
            return "Username must be 3 to 20 characters."
        if re.fullmatch(USERNAME_RE, value) is None:
            return "Username must start with a letter and use only letters, numbers, . _ or -."
        return None

    @staticmethod
    def name(value, label="Name"):
        value = (value or "").strip()
        if not value:
            return f"Please enter your {label.lower()}."
        if len(value) > 40:
            return f"{label} must be 40 characters or fewer."
        if re.fullmatch(NAME_RE, value) is None:
            return f"{label} can only contain letters, spaces, apostrophes and hyphens."
        return None

    @staticmethod
    def phone(value, required=False):
        digits = re.sub(r"[\s\-()]", "", value or "")    # allow "7700 900 123"
        if not digits:
            return "Please enter your phone number." if required else None
        if re.fullmatch(PHONE_RE, digits) is None:
            return "Phone number must be 6 to 15 digits."
        return None

    @staticmethod
    def phone_code(value):
        """
        Stage 4 (lookup): the country code must be one the app offers (countries.py),
        e.g. "+44" or "+92". Stops a typed or tampered value like "+999" or "abc".
        """
        from calmora.core.countries import COUNTRIES          # imported here: countries is data-only
        if (value or "").strip() not in {dial for _name, dial, _iso in COUNTRIES}:
            return "Please choose a country code from the list."
        return None

    @staticmethod
    def date_of_birth(value, today=None):
        """Stage 4 (range): a real date, not in the future, and age >= MINIMUM_AGE."""
        today = today or date.today()
        parsed, error = parse_date(value, "date of birth")
        if error:
            return error
        if parsed > today:
            return "Date of birth cannot be in the future."
        if age_on(parsed, today) < config.MINIMUM_AGE:
            return f"You must be at least {config.MINIMUM_AGE} years old to register."
        if parsed.year < 1900:
            return "Please check the year of your date of birth."
        return None

    @staticmethod
    def gender(value):
        if value not in GENDERS:
            return "Please choose a gender option."
        return None

    @staticmethod
    def required_text(value, label, max_length=200):
        value = (value or "").strip()
        if not value:
            return f"Please enter {label.lower()}."
        if len(value) > max_length:
            return f"{label} must be {max_length} characters or fewer."
        return None


# ===========================================================================
# Helpers used by the validators and by other services
# ===========================================================================
# Dates are SHOWN and typed as DD-MM-YYYY (e.g. 21-04-2008). They are STORED as
# YYYY-MM-DD, because that format sorts correctly as text and SQLite's date
# functions understand it. parse_date() accepts both, so either works anywhere.
DISPLAY_DATE_FORMAT = "%d-%m-%Y"
ACCEPTED_DATE_FORMATS = ("%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", DATE_FORMAT)


def parse_date(value, label="date"):
    """
    Convert typed date text to a date object.
    Accepts DD-MM-YYYY (also with / or .) and the stored YYYY-MM-DD.
    Returns (date, None) when valid, or (None, "error message") when not.
    strptime also rejects impossible dates such as 30-02-2026.
    """
    value = (value or "").strip()
    if not value:
        return None, f"Please enter a {label}."
    for fmt in ACCEPTED_DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt).date(), None
        except ValueError:
            continue
    return None, f"Please enter the {label} as DD-MM-YYYY (e.g. 21-04-2008)."


def to_display_date(iso_text):
    """'2008-04-21' -> '21-04-2008' (returns the input unchanged if it isn't a date)."""
    parsed, error = parse_date(iso_text)
    return parsed.strftime(DISPLAY_DATE_FORMAT) if not error else (iso_text or "")


def to_storage_date(text):
    """'21-04-2008' -> '2008-04-21' (returns the input unchanged if it isn't a date)."""
    parsed, error = parse_date(text)
    return parsed.isoformat() if not error else (text or "")


def age_on(birth, today):
    """Whole years between birth and today (subtract 1 if the birthday hasn't happened yet)."""
    had_birthday = (today.month, today.day) >= (birth.month, birth.day)
    return today.year - birth.year - (0 if had_birthday else 1)


def validate_registration(data, today=None):
    """
    Multi-stage validation of the whole sign-up form.

    Input : dict with keys username, first_name, last_name, email, phone,
            date_of_birth, gender, password, confirm_password
    Output: dict {field_name: error_message}. An EMPTY dict means valid.

    Fields are checked in the same order they appear on the screen so the
    first error shown matches the first box the user needs to fix.
    """
    errors = {}
    checks = [
        ("username", Validator.username(data.get("username"))),
        ("first_name", Validator.name(data.get("first_name"), "First name")),
        ("last_name", Validator.name(data.get("last_name"), "Last name")),
        ("email", Validator.email(data.get("email"))),
        ("phone", Validator.phone(data.get("phone"))),
        ("date_of_birth", Validator.date_of_birth(data.get("date_of_birth"), today)),
        ("gender", Validator.gender(data.get("gender"))),
        ("password", Validator.password(data.get("password"))),
    ]
    for field, message in checks:
        if message:
            errors[field] = message
    # The country code shares the phone field's error line on the form.
    if "phone" not in errors and data.get("phone"):
        code_problem = Validator.phone_code(data.get("phone_code", "+44"))
        if code_problem:
            errors["phone"] = code_problem
    # Confirmation is only compared once the password itself is valid.
    if "password" not in errors and data.get("password") != data.get("confirm_password"):
        errors["confirm_password"] = "The two passwords do not match."
    return errors

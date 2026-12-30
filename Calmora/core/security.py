import hashlib
import hmac
import re
import secrets
from datetime import date, datetime

from calmora import config

ALGORITHM = "pbkdf2_sha256"

EMAIL_RE = r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"

PASSWORD_RE = (
    r"^(?=.*[A-Z])"
    r"(?=.*[a-z])"
    r"(?=.*\d)"
    r"(?=.*[!@#$%^&*()_+\-=\[\]{};':\"\\|,.<>/?~`])"
    r".+$"
)

USERNAME_RE = r"^[A-Za-z][A-Za-z0-9._-]{2,19}$"

NAME_RE = r"^[^\W\d_]+(?:[ '\-][^\W\d_]+)*$"

PHONE_RE = r"^\d{6,15}$"

DATE_FORMAT = "%Y-%m-%d"
GENDERS = ("Female", "Male", "Non-binary", "Other", "Prefer not to say")


def hash_password(password, iterations=None, salt=None):
    iterations = iterations or config.PBKDF2_ITERATIONS
    salt = salt if salt is not None else secrets.token_bytes(config.SALT_BYTES)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"{ALGORITHM}${iterations}${salt.hex()}${digest.hex()}"


def verify_password(password, stored):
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
    return hmac.compare_digest(digest, expected)


class Validator:
    @staticmethod
    def email(value):
        value = (value or "").strip()
        if not value:
            return "Please enter your email address."
        if len(value) > 254:
            return "Email address is too long."
        if re.fullmatch(EMAIL_RE, value) is None:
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
        digits = re.sub(r"[\s\-()]", "", value or "")
        if not digits:
            return "Please enter your phone number." if required else None
        if re.fullmatch(PHONE_RE, digits) is None:
            return "Phone number must be 6 to 15 digits."
        return None

    @staticmethod
    def phone_code(value):
        from calmora.core.countries import COUNTRIES
        if (value or "").strip() not in {dial for _name, dial, _iso in COUNTRIES}:
            return "Please choose a country code from the list."
        return None

    @staticmethod
    def date_of_birth(value, today=None):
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


DISPLAY_DATE_FORMAT = "%d-%m-%Y"
ACCEPTED_DATE_FORMATS = ("%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", DATE_FORMAT)


def parse_date(value, label="date"):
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
    parsed, error = parse_date(iso_text)
    return parsed.strftime(DISPLAY_DATE_FORMAT) if not error else (iso_text or "")


def to_storage_date(text):
    parsed, error = parse_date(text)
    return parsed.isoformat() if not error else (text or "")


def age_on(birth, today):
    had_birthday = (today.month, today.day) >= (birth.month, birth.day)
    return today.year - birth.year - (0 if had_birthday else 1)


def validate_registration(data, today=None):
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
    if "phone" not in errors and data.get("phone"):
        code_problem = Validator.phone_code(data.get("phone_code", "+44"))
        if code_problem:
            errors["phone"] = code_problem
    if "password" not in errors and data.get("password") != data.get("confirm_password"):
        errors["confirm_password"] = "The two passwords do not match."
    return errors

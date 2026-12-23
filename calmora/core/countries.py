"""
countries.py - Country dialling codes + live search
===================================================

Used by the phone-number field on Sign Up and Settings ("Live country searching"
from the original signup.py, which used the pycountry/phonenumbers packages).
A built-in list is used instead so the app has fewer dependencies and works
offline. Add more rows to COUNTRIES if needed.

filter_countries() is a linear search that runs on every key press: as the user
types "pak" the list immediately narrows to Pakistan. Matching on the dial code
also works ("+92").
"""

# (country name, dialling code, ISO 3166 code used for the flag image in calmora/assets/flags)
COUNTRIES = [
    ("United Kingdom", "+44", "GB"),
    ("Pakistan", "+92", "PK"),
    ("United States", "+1", "US"),
    ("Canada", "+1", "CA"),
    ("India", "+91", "IN"),
    ("Bangladesh", "+880", "BD"),
    ("United Arab Emirates", "+971", "AE"),
    ("Saudi Arabia", "+966", "SA"),
    ("Qatar", "+974", "QA"),
    ("Kuwait", "+965", "KW"),
    ("Oman", "+968", "OM"),
    ("Bahrain", "+973", "BH"),
    ("Ireland", "+353", "IE"),
    ("France", "+33", "FR"),
    ("Germany", "+49", "DE"),
    ("Spain", "+34", "ES"),
    ("Italy", "+39", "IT"),
    ("Netherlands", "+31", "NL"),
    ("Belgium", "+32", "BE"),
    ("Portugal", "+351", "PT"),
    ("Poland", "+48", "PL"),
    ("Sweden", "+46", "SE"),
    ("Norway", "+47", "NO"),
    ("Denmark", "+45", "DK"),
    ("Switzerland", "+41", "CH"),
    ("Turkey", "+90", "TR"),
    ("Egypt", "+20", "EG"),
    ("Nigeria", "+234", "NG"),
    ("Kenya", "+254", "KE"),
    ("South Africa", "+27", "ZA"),
    ("Ghana", "+233", "GH"),
    ("China", "+86", "CN"),
    ("Japan", "+81", "JP"),
    ("South Korea", "+82", "KR"),
    ("Malaysia", "+60", "MY"),
    ("Singapore", "+65", "SG"),
    ("Indonesia", "+62", "ID"),
    ("Philippines", "+63", "PH"),
    ("Australia", "+61", "AU"),
    ("New Zealand", "+64", "NZ"),
    ("Brazil", "+55", "BR"),
    ("Mexico", "+52", "MX"),
    ("Argentina", "+54", "AR"),
    ("Afghanistan", "+93", "AF"),
    ("Iran", "+98", "IR"),
    ("Sri Lanka", "+94", "LK"),
    ("Nepal", "+977", "NP"),
    ("Jordan", "+962", "JO"),
    ("Morocco", "+212", "MA"),
]


def filter_countries(query):
    """Return (name, code, iso) rows whose name or code contains the query (case-insensitive)."""
    query = (query or "").strip().lower()
    if not query:
        return list(COUNTRIES)
    return [row for row in COUNTRIES if query in row[0].lower() or query in row[1]]


def iso_for_code(code):
    """First country with this dialling code, e.g. '+44' -> 'GB' (for showing the flag)."""
    return next((iso for _name, dial, iso in COUNTRIES if dial == code), None)

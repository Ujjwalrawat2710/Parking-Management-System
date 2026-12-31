import re
from typing import Optional, Tuple

INDIAN_STATE_CODES = (
    "AN|AP|AR|AS|BR|CG|CH|DD|DL|DN|GA|GJ|HP|HR|JH|JK|"
    "KA|KL|LA|LD|MH|ML|MN|MP|MZ|NL|OD|OR|PB|PY|RJ|SK|"
    "TG|TN|TR|TS|UK|UP|WB"
)

STANDARD_INDIAN_PLATE_RE = re.compile(
    rf"^({INDIAN_STATE_CODES})[0-9]{{2}}[A-Z]{{1,3}}[0-9]{{4}}$"
)
DELHI_SHORT_PLATE_RE = re.compile(r"^DL[0-9]{1,2}[A-Z]{1,3}[0-9]{4}$")
BH_SERIES_PLATE_RE = re.compile(r"^[0-9]{2}BH[0-9]{4}[A-HJ-NP-Z]{1,2}$")

UNREADABLE_PLATE_TOKENS = {
    "UNREADABLE", "UNKNOWN", "INVALID", "NONE", "NULL", "NA", "N/A",
    "BLUR", "BLURRY", "DAMAGED", "MISSING", "ERR", "ERROR"
}


def normalize_plate(plate: Optional[str]) -> str:
    if not plate:
        return ""
    return re.sub(r"[\s\-]+", "", plate.strip().upper())


def is_unreadable_plate(plate: Optional[str]) -> bool:
    if not plate or not plate.strip():
        return True
    cleaned = plate.strip().upper()
    compact = normalize_plate(cleaned)
    if cleaned in UNREADABLE_PLATE_TOKENS or compact in UNREADABLE_PLATE_TOKENS:
        return True
    if re.search(r"[^A-Z0-9\s\-]", cleaned):
        return True
    return False


def validate_indian_plate(plate: Optional[str]) -> Tuple[bool, Optional[str]]:
    """Validate Indian vehicle registration number (Standard RTO, Delhi short, or BH series)."""
    if not plate or not plate.strip():
        return False, "Number plate is empty or unreadable."

    cleaned = plate.strip().upper()
    compact = normalize_plate(cleaned)

    if cleaned in UNREADABLE_PLATE_TOKENS or compact in UNREADABLE_PLATE_TOKENS:
        return False, f"Number plate '{cleaned}' is marked unreadable or invalid."
    if re.search(r"[^A-Z0-9\s\-]", cleaned):
        return False, f"Number plate '{cleaned}' contains unreadable or invalid characters."

    if (
        STANDARD_INDIAN_PLATE_RE.match(compact)
        or DELHI_SHORT_PLATE_RE.match(compact)
        or BH_SERIES_PLATE_RE.match(compact)
    ):
        return True, None

    return (
        False,
        f"Invalid Indian vehicle registration format '{cleaned}'. Expected format like 'KA 01 AB 1234', 'DL 1C AA 1234', or '22 BH 1234 AB'."
    )

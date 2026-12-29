from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
CODE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{1,39}$")

ROLES = ("Customer", "Employee", "Admin", "Owner")
TANK_STATUSES = ("Active", "Maintenance", "Inactive")
BATCH_STATUSES = ("Active", "Growing", "Ready", "Closed")
ADJUSTMENT_TYPES = ("Add", "Subtract", "Set")
ENQUIRY_STATUSES = ("New", "In review", "Quoted", "Closed")
QUOTATION_STATUSES = ("Draft", "Sent", "Accepted", "Rejected")


def clean_str(value, max_len=255):
    if value is None:
        return ""
    return str(value).strip()[:max_len]


def is_valid_email(value):
    return bool(value and EMAIL_RE.match(value))


def is_valid_code(value):
    return bool(value and CODE_RE.match(value))


def parse_whole_number(raw, field_name, min_value=0, max_value=10_000_000):
    """Parse a strict whole number (integer). Rejects decimals, blanks, negatives, text."""
    s = clean_str(raw, 40)
    if s == "":
        return None, f"{field_name} is required."
    if not re.fullmatch(r"-?\d+", s):
        return None, f"{field_name} must be a whole number."
    try:
        val = int(s)
    except ValueError:
        return None, f"{field_name} must be a valid whole number."
    if val < min_value:
        if min_value == 0:
            return None, f"{field_name} cannot be negative."
        return None, f"{field_name} must be at least {min_value}."
    if val > max_value:
        return None, f"{field_name} cannot exceed {max_value:,}."
    return val, None


def parse_money(raw, field_name, min_value=Decimal("0.00"), max_value=Decimal("999999999.99")):
    """Parse a non-negative monetary amount rounded to 2 decimal places."""
    s = clean_str(raw, 40).replace(",", "")
    if s == "":
        return None, f"{field_name} is required."
    try:
        val = Decimal(s).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return None, f"{field_name} must be a valid number."
    if val < min_value:
        return None, f"{field_name} cannot be negative."
    if val > max_value:
        return None, f"{field_name} is too large."
    return val, None


def parse_iso_date(raw, field_name, allow_empty=False):
    s = clean_str(raw, 20)
    if s == "":
        if allow_empty:
            return None, None
        return None, f"{field_name} is required."
    try:
        return date.fromisoformat(s), None
    except ValueError:
        return None, f"{field_name} must be a valid date (YYYY-MM-DD)."


def validate_password(password):
    if not password or len(password) < 8:
        return "Password must be at least 8 characters long."
    if len(password) > 128:
        return "Password is too long."
    return None

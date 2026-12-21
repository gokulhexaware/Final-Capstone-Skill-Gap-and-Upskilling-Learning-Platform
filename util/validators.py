from datetime import date, datetime
from exception.custom_exceptions import InvalidInputError, InvalidSkillLevelError

MIN_SKILL_LEVEL = 1
MAX_SKILL_LEVEL = 5
MAX_LEVEL_GAIN = MAX_SKILL_LEVEL - 1


def require_text(value, field, max_length=255):
    text = "" if value is None else str(value).strip()
    if not text:
        raise InvalidInputError(f"{field} cannot be empty.")
    if len(text) > max_length:
        raise InvalidInputError(f"{field} cannot be longer than {max_length} characters.")
    return text


def optional_text(value, field, max_length=255):
    text = "" if value is None else str(value).strip()
    return require_text(text, field, max_length) if text else None


def require_int(value, field, minimum=1):
    text = "" if value is None else str(value).strip()
    if not text:
        raise InvalidInputError(f"{field} cannot be empty.")
    try:
        number = int(text)
    except ValueError:
        raise InvalidInputError(f"{field} must be a whole number.") from None
    if number < minimum:
        raise InvalidInputError(f"{field} must be at least {minimum}.")
    return number


def validate_skill_level(level):
    try:
        number = int(str(level).strip())
    except ValueError:
        raise InvalidSkillLevelError(level) from None
    if not MIN_SKILL_LEVEL <= number <= MAX_SKILL_LEVEL:
        raise InvalidSkillLevelError(level)
    return number


def validate_level_gain(gain):
    number = require_int(gain, "Level gain")
    if number > MAX_LEVEL_GAIN:
        raise InvalidInputError(f"Level gain cannot be more than {MAX_LEVEL_GAIN}.")
    return number


def parse_date(value, field="Date"):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return datetime.strptime(str(value).strip(), "%Y-%m-%d").date()
    except ValueError:
        raise InvalidInputError(f"{field} must be a valid date in YYYY-MM-DD format.") from None

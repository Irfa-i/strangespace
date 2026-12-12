"""Input validation, HTML/script rejection, spam checks, and safety flags."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

ALLOWED_MOODS = (
    "Happiness",
    "Kindness",
    "Motivation",
    "Friendship",
    "Humour",
    "Loneliness",
    "Random Thoughts",
    "Life Advice",
    "Unspoken Feelings",
)

SUPPORTED_REACTIONS = ("heart", "sunflower", "hug", "sparkle", "smile")

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_HTML_TAG_RE = re.compile(r"</?[a-zA-Z][^>]*>")
_DANGEROUS_PATTERN_RE = re.compile(
    r"(?:<\s*script|</\s*script|javascript:|vbscript:|data\s*:\s*text/html|"
    r"on(?:load|error|click|dblclick|mouseover|focus|blur|submit|input)\s*=)",
    re.IGNORECASE,
)
_REPEATED_CHARS_RE = re.compile(r"(.)\1{11,}")
_URL_RE = re.compile(r"(?:https?://|www\.)\S+|\b[a-z0-9-]{2,}\.(?:com|net|org|io|co|me|xyz|info)\b", re.IGNORECASE)
_EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
_PHONE_RE = re.compile(r"(?:\+?\d[\d\s().-]{7,}\d)")
_HANDLE_RE = re.compile(r"(?:^|\s)@[A-Za-z0-9_]{3,}")

_SPAM_PHRASES = (
    "buy followers",
    "free crypto",
    "crypto giveaway",
    "click here for free",
    "earn $",
    "dm me on telegram",
    "whatsapp me",
)


class ValidationError(Exception):
    """Domain validation error carrying HTTP status and structured error code."""

    def __init__(self, code: str, message: str, status_code: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class ValidatedSubmission:
    message_text: str
    mood: str | None
    content_hash: str
    review_flags: tuple[str, ...]


def strip_unsafe_html(text: str) -> str:
    """Remove control characters and strip any HTML tag syntax."""
    cleaned = _CONTROL_CHARS_RE.sub("", text)
    return _HTML_TAG_RE.sub("", cleaned).strip()


def validate_mood(raw_mood: object) -> str | None:
    """Validate an optional mood category against ALLOWED_MOODS."""
    if raw_mood is None or str(raw_mood).strip() == "":
        return None
    candidate = str(raw_mood).strip()
    if candidate not in ALLOWED_MOODS:
        raise ValidationError("INVALID_MOOD", "Unsupported mood category.", 400)
    return candidate


def validate_text_body(raw_text: object, max_length: int = 500, label: str = "Message") -> tuple[str, tuple[str, ...]]:
    """Shared validation for messages and anonymous replies."""
    if not isinstance(raw_text, str):
        raise ValidationError("INVALID_INPUT", f"{label} text must be a string.", 400)

    cleaned = _CONTROL_CHARS_RE.sub("", raw_text).strip()
    if not cleaned:
        raise ValidationError("EMPTY_MESSAGE", f"{label} cannot be empty.", 400)

    if len(cleaned) > max_length:
        raise ValidationError(
            "MESSAGE_TOO_LONG",
            f"{label} must not exceed {max_length} characters.",
            400,
        )

    if _DANGEROUS_PATTERN_RE.search(cleaned) or _HTML_TAG_RE.search(cleaned):
        raise ValidationError(
            "UNSAFE_CONTENT",
            "HTML and script content are not permitted.",
            400,
        )

    lowered = cleaned.lower()
    if _REPEATED_CHARS_RE.search(cleaned) or any(phrase in lowered for phrase in _SPAM_PHRASES):
        raise ValidationError(
            "PROHIBITED_CONTENT",
            f"{label} triggered spam or prohibited content rules.",
            400,
        )

    review_flags: list[str] = []
    if _URL_RE.search(cleaned):
        review_flags.append("contains_url")
    if _EMAIL_RE.search(cleaned) or _PHONE_RE.search(cleaned) or _HANDLE_RE.search(cleaned):
        review_flags.append("contains_contact_detail")

    return cleaned, tuple(review_flags)


def validate_submission(
    raw_text: object,
    raw_mood: object = None,
    max_length: int = 500,
) -> ValidatedSubmission:
    """Validate an anonymous message submission and return normalized data."""
    cleaned, review_flags = validate_text_body(raw_text, max_length=max_length, label="Message")
    mood = validate_mood(raw_mood)

    normalized = re.sub(r"\s+", " ", cleaned).strip().lower()
    content_hash = hashlib.sha256(normalized.encode("utf-8")).hexdigest()

    return ValidatedSubmission(
        message_text=cleaned,
        mood=mood,
        content_hash=content_hash,
        review_flags=review_flags,
    )


def validate_reaction(reaction_type: object) -> str:
    """Validate supported reaction type."""
    if not isinstance(reaction_type, str):
        raise ValidationError("INVALID_REACTION", "Reaction type must be a string.", 400)
    clean = reaction_type.strip().lower()
    if clean not in SUPPORTED_REACTIONS:
        raise ValidationError("INVALID_REACTION", "Unsupported reaction type.", 400)
    return clean


def validate_report_reason(reason: object) -> str:
    """Validate and sanitize a report reason."""
    if not isinstance(reason, str):
        raise ValidationError("INVALID_REASON", "Report reason is required.", 400)
    if _DANGEROUS_PATTERN_RE.search(reason) or _HTML_TAG_RE.search(reason):
        raise ValidationError("UNSAFE_CONTENT", "HTML is not permitted in report reasons.", 400)
    clean = strip_unsafe_html(reason)
    if not clean:
        raise ValidationError("INVALID_REASON", "Report reason cannot be empty.", 400)
    if len(clean) > 200:
        raise ValidationError("REASON_TOO_LONG", "Report reason must be 200 characters or fewer.", 400)
    return clean

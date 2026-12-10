"""Configurable password validation."""

import re

from pydantic import BaseModel

from backend.utils.exceptions import ValidationError


def validate_password(password: str, minimum_length: int = 12) -> None:
    if len(password) < minimum_length:
        raise ValidationError(f"Password must be at least {minimum_length} characters")
    if not re.search(r"[A-Z]", password):
        raise ValidationError("Password must include an uppercase letter")
    if not re.search(r"[a-z]", password):
        raise ValidationError("Password must include a lowercase letter")
    if not re.search(r"\d", password):
        raise ValidationError("Password must include a number")

from __future__ import annotations

from typing import Dict, List, Literal, Optional

import phonenumbers
from email_validator import EmailNotValidError, validate_email
from pydantic import BaseModel, EmailStr, field_validator


class CandidateInfo(BaseModel):
    name: str
    email: EmailStr
    phone: str
    position: str
    resume: Optional[str] = None

    @field_validator("name", "position")
    @classmethod
    def must_not_be_empty(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("must not be empty")
        return value.strip()

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise ValueError("phone is required")
        try:
            parsed = phonenumbers.parse(value, None)
            if not phonenumbers.is_possible_number(parsed) or not phonenumbers.is_valid_number(parsed):
                raise ValueError("invalid phone number")
            return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
        except Exception as exc:
            raise ValueError(f"invalid phone number: {exc}") from exc


class Candidate(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    experience_years: Optional[float] = None
    desired_positions: List[str] = []
    location: Optional[str] = None
    tech_stack: List[str] = []
    questions: List[str] = []
    conversation: List[Dict[str, str]] = []

    @field_validator("email")
    @classmethod
    def validate_email_address(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        v = value.strip()
        if not v:
            return None
        try:
            info = validate_email(v, check_deliverability=False)
            return info.normalized
        except EmailNotValidError as exc:
            raise ValueError(f"invalid email: {exc}")

    @field_validator("phone")
    @classmethod
    def normalize_phone_optional(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        v = value.strip()
        if not v:
            return None
        try:
            parsed = phonenumbers.parse(v, None)
            if not phonenumbers.is_possible_number(parsed) or not phonenumbers.is_valid_number(parsed):
                raise ValueError("invalid phone number")
            return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
        except Exception as exc:
            # keep as-is but still raise to be explicit per requirement
            raise ValueError(f"invalid phone number: {exc}") from exc

    @staticmethod
    def _split_list(value: Optional[str | List[str]]) -> List[str]:
        if value is None:
            return []
        if isinstance(value, list):
            parts = value
        else:
            parts = [p for chunk in value.split(";") for p in chunk.split(",")]
        cleaned = [p.strip() for p in parts if isinstance(p, str) and p.strip()]
        # Deduplicate while preserving order
        seen = set()
        result: List[str] = []
        for item in cleaned:
            key = item.lower()
            if key not in seen:
                seen.add(key)
                result.append(item)
        return result

    @field_validator("desired_positions", mode="before")
    @classmethod
    def normalize_positions(cls, value):  # type: ignore[override]
        return Candidate._split_list(value)

    @field_validator("tech_stack", mode="before")
    @classmethod
    def normalize_tech_stack(cls, value):  # type: ignore[override]
        return Candidate._split_list(value)

    @field_validator("experience_years", mode="before")
    @classmethod
    def coerce_and_clamp_years(cls, value):  # type: ignore[override]
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        try:
            years = float(value)
        except Exception:
            raise ValueError("experience_years must be numeric")
        years = max(0.0, min(50.0, years))
        return years


def mask_email(email: Optional[str]) -> Optional[str]:
    if not email:
        return email
    try:
        local, _, domain = email.partition("@")
        if not local or not domain:
            return email
        masked_local = (local[0] + "***") if len(local) >= 1 else "***"
        return f"{masked_local}@{domain}"
    except Exception:
        return email


def mask_phone(phone: Optional[str]) -> Optional[str]:
    if not phone:
        return phone
    digits = [c for c in phone if c.isdigit()]
    if len(digits) <= 4:
        return "+** *****" + ("".join(digits))
    last4 = "".join(digits[-4:])
    return "+** *****" + last4


def missing_fields(candidate: Candidate) -> List[str]:
    order = [
        "name",
        "email",
        "phone",
        "experience_years",
        "desired_positions",
        "location",
        "tech_stack",
    ]

    missing: List[str] = []
    for field in order:
        value = getattr(candidate, field, None)
        if value is None:
            missing.append(field)
            continue
        if isinstance(value, str) and not value.strip():
            missing.append(field)
            continue
        if isinstance(value, list) and len(value) == 0:
            missing.append(field)
            continue
    return missing



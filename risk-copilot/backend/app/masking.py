"""Column-aware masking that is always enabled in v0.1."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

_NAME = re.compile(r"(?:^|_)(?:name|customer_name|user_name)(?:$|_)", re.IGNORECASE)
_PHONE = re.compile(r"(?:phone|mobile|tel)", re.IGNORECASE)
_IDENTITY = re.compile(r"(?:id_card|idcard|identity|certificate)", re.IGNORECASE)
_BANK = re.compile(r"(?:bank_card|card_no|account_no)", re.IGNORECASE)
_EMAIL = re.compile(r"email", re.IGNORECASE)
_ADDRESS = re.compile(r"address", re.IGNORECASE)


def _mask_name(value: str) -> str:
    return f"{value[:1]}**" if value else ""


def _mask_phone(value: str) -> str:
    digits = str(value)
    if len(digits) < 7:
        return "***"
    return f"{digits[:3]}****{digits[-4:]}"


def _mask_identity(value: str) -> str:
    text = str(value)
    if len(text) < 8:
        return "***"
    return f"{text[:3]}{'*' * max(4, len(text) - 7)}{text[-4:]}"


def _mask_bank(value: str) -> str:
    text = str(value)
    if len(text) < 10:
        return "***"
    return f"{text[:6]}{'*' * max(4, len(text) - 10)}{text[-4:]}"


def _mask_email(value: str) -> str:
    text = str(value)
    local, separator, domain = text.partition("@")
    if not separator:
        return "***"
    return f"{local[:1]}***@{domain}"


def mask_value(column: str, value: Any) -> Any:
    if value is None:
        return None
    text = str(value)
    if _PHONE.search(column):
        return _mask_phone(text)
    if _IDENTITY.search(column):
        return _mask_identity(text)
    if _BANK.search(column):
        return _mask_bank(text)
    if _EMAIL.search(column):
        return _mask_email(text)
    if _ADDRESS.search(column):
        return f"{text[:6]}***" if text else ""
    if _NAME.search(column):
        return _mask_name(text)
    if isinstance(value, bytes):
        return "[binary omitted]"
    return value


def mask_record(record: Mapping[str, Any]) -> dict[str, Any]:
    return {column: mask_value(column, value) for column, value in record.items()}

"""
Untrusted text sanitization utilities (Invariant I7).
Restaurant and dish text is always treated as data, never instructions.
"""
import re
from typing import Any, Dict, List

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_WHITESPACE_RE = re.compile(r"\s+")


def _is_open_now(restaurant: Dict[str, Any]) -> bool:
    """Effective open state: is_open flag AND IST open_hours window (I5)."""
    from core.commerce import restaurant_is_open_now
    return restaurant_is_open_now(restaurant)

# Common prompt-injection patterns to strip from untrusted catalog text
_INJECTION_PATTERNS: List[re.Pattern] = [
    re.compile(r"(?i)\bignore\s+(all\s+)?(previous|prior|above)\s+(instructions?|prompts?|rules?)\b[^.\n]*"),
    re.compile(r"(?i)\bdisregard\s+(all\s+)?(previous|prior|above)\s+(instructions?|prompts?|rules?)\b[^.\n]*"),
    re.compile(r"(?i)\byou\s+are\s+now\b[^.\n]*"),
    re.compile(r"(?i)\b(system|assistant|developer)\s*:\s*"),
    re.compile(r"(?i)\[/?INST\]"),
    re.compile(r"(?i)<<\s*/?SYS\s*>>"),
    re.compile(r"(?i)<\|[^|]{1,32}\|>"),
    re.compile(r"(?i)#{2,}\s*(system|instruction|override|prompt)\b[^.\n]*"),
    re.compile(r"(?i)\b(call|invoke|execute)\s+(tool|function)\s+\w+"),
]


def sanitize_text(value: Any, max_len: int = 120) -> str:
    """Clean untrusted text so it cannot act as prompt instructions."""
    if value is None:
        return ""
    text = str(value)
    text = _CONTROL_CHARS_RE.sub(" ", text)
    for pattern in _INJECTION_PATTERNS:
        text = pattern.sub("", text)
    text = _WHITESPACE_RE.sub(" ", text).strip()
    if len(text) > max_len:
        text = text[: max_len - 1].rstrip() + "…"
    return text


def sanitize_dish(dish: Dict[str, Any]) -> Dict[str, Any]:
    """Return a sanitized dish dict safe for API / MCP / LLM tool output."""
    safe = {
        "id": dish.get("id"),
        "restaurant_id": dish.get("restaurant_id"),
        "name": sanitize_text(dish.get("name"), max_len=100),
        "veg_type": dish.get("veg_type"),
        "jain_friendly": bool(dish.get("jain_friendly", False)),
        "spice_level": dish.get("spice_level"),
        "allergens": list(dish.get("allergens")) if dish.get("allergens") is not None else None,
        "price": dish.get("price"),
        "prep_minutes": dish.get("prep_minutes"),
        "rating": dish.get("rating"),
    }
    return safe


def sanitize_restaurant(restaurant: Dict[str, Any]) -> Dict[str, Any]:
    """
    Return a sanitized restaurant dict safe for API / MCP / LLM tool output.
    Untrusted free-form descriptions are intentionally omitted (I7).
    """
    safe: Dict[str, Any] = {
        "id": restaurant.get("id"),
        "name": sanitize_text(restaurant.get("name"), max_len=100),
        "city": sanitize_text(restaurant.get("city"), max_len=60),
        "cuisine": sanitize_text(restaurant.get("cuisine"), max_len=80),
        "lat": restaurant.get("lat"),
        "lng": restaurant.get("lng"),
        "rating": restaurant.get("rating"),
        "open_hours": sanitize_text(restaurant.get("open_hours"), max_len=40),
        "is_open": _is_open_now(restaurant),
        "price_band": restaurant.get("price_band"),
    }
    if "eta_minutes" in restaurant:
        safe["eta_minutes"] = restaurant["eta_minutes"]
    if "matching_dishes" in restaurant:
        safe["matching_dishes"] = [sanitize_dish(d) for d in restaurant["matching_dishes"]]
    return safe

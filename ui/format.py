"""Centralized number, percentage-point, and localized datetime formatters."""

from __future__ import annotations

import math
import os
from datetime import datetime, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def _is_missing_number(value: float | int | None) -> bool:
    if value is None or isinstance(value, bool):
        return True
    try:
        return math.isnan(float(value)) or math.isinf(float(value))
    except (TypeError, ValueError):
        return True


def percent(value: float | int | None) -> str:
    """Format a [0, 1] score as a whole percentage string (e.g. 0.8095 -> '81%')."""
    if _is_missing_number(value):
        return "—"
    return f"{round(float(value) * 100):.0f}%"


def points(delta: float | int | None) -> str:
    """Format a score delta as signed percentage points (e.g. 0.04 -> '+4 pts')."""
    if _is_missing_number(delta):
        return "—"
    pts = round(float(delta) * 100)
    if pts == 0:
        return "0 pts"
    return f"{pts:+d} pts"


def brier_percent(value: float | int | None) -> str:
    """Format Brier score as whole-percentage Calibration Error (Brier x 100)."""
    return percent(value)


def _get_display_tz() -> tzinfo:
    tz_name = os.getenv("DISPLAY_TIMEZONE", "Asia/Kolkata") or "Asia/Kolkata"
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        if tz_name == "Asia/Kolkata":
            return timezone(timedelta(hours=5, minutes=30), name="IST")
        return timezone.utc


def _parse_utc_iso(iso_str: str | None) -> datetime | None:
    if not iso_str:
        return None
    raw = str(iso_str).strip()
    if not raw:
        return None
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def format_datetime(iso_str: str | None) -> str:
    """Convert a stored UTC ISO timestamp to '8 Dec 2026, 12:17 PM' in DISPLAY_TIMEZONE."""
    dt_utc = _parse_utc_iso(iso_str)
    if dt_utc is None:
        return "—"
    local_dt = dt_utc.astimezone(_get_display_tz())
    hour = local_dt.strftime("%I").lstrip("0") or "12"
    return f"{local_dt.day} {local_dt.strftime('%b %Y')}, {hour}:{local_dt.strftime('%M %p')}"


def relative_time(iso_str: str | None, now: datetime | None = None) -> str:
    """Return a concise relative time label like '5 min ago'."""
    dt_utc = _parse_utc_iso(iso_str)
    if dt_utc is None:
        return "—"
    ref = now.astimezone(timezone.utc) if now else datetime.now(timezone.utc)
    seconds = max(0, int((ref - dt_utc).total_seconds()))
    if seconds < 60:
        return "just now"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} min ago"
    hours = minutes // 60
    if hours < 24:
        return f"{hours} hr ago"
    days = hours // 24
    return f"{days} d ago"

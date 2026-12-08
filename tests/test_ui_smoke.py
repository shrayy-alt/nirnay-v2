"""Smoke and display-label scan tests for the multi-domain Nirnay Streamlit UI in app.py."""

from __future__ import annotations

import re
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"

EXPECTED_PAGES = [
    "Dashboard",
    "New Decision",
    "Audit Trail",
    "Outcomes & Learning",
    "Settings",
]

EXPECTED_RECRUITMENT_PAGES = [
    "Dashboard",
    "New Screening",
    "Candidate Ranking",
    "Audit Trail",
    "Decision Review",
    "Outcomes & Learning",
    "Settings",
]

_SNAKE_CASE_RE = re.compile(r"\b[a-z]+_[a-z0-9_]+\b")
_RAW_DECISION_RE = re.compile(r"\b(?:ESCALATE_TO_HUMAN|NOT_RECOMMENDED|NEEDS_REVIEW)\b")
_RAW_DECIMAL_SCORE_RE = re.compile(r"(?<!\d)0\.\d{2,4}(?!\d)")
_STYLE_BLOCK_RE = re.compile(r"<style[^>]*>.*?</style>", re.DOTALL | re.IGNORECASE)
_HTML_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(text: str) -> str:
    without_style = _STYLE_BLOCK_RE.sub(" ", text)
    return _HTML_TAG_RE.sub(" ", without_style)


def _assert_no_raw_tokens(at: AppTest, page_name: str) -> None:
    visible_texts: list[str] = []
    for metric in at.metric:
        visible_texts.extend([str(metric.label), str(metric.value), str(metric.delta or "")])
    for block in [*at.markdown, *at.caption, *at.success, *at.info, *at.warning, *at.error]:
        visible_texts.append(_strip_html(str(block.value)))

    for df_widget in at.dataframe:
        df = df_widget.value
        for col in df.columns:
            for val in df[col].tolist():
                if isinstance(val, str):
                    visible_texts.append(val)

    for text in visible_texts:
        assert not _SNAKE_CASE_RE.search(text), f"[{page_name}] Raw snake_case found in UI text: {text!r}"
        assert not _RAW_DECISION_RE.search(text), f"[{page_name}] Raw decision enum found in UI text: {text!r}"
        assert not _RAW_DECIMAL_SCORE_RE.search(text), f"[{page_name}] Raw 0.xx score found in UI text: {text!r}"


def test_app_boots_cleanly_with_five_sidebar_pages() -> None:
    """App should boot with zero exceptions and render all five sidebar pages cleanly."""
    at = AppTest.from_file(APP_PATH, default_timeout=30)
    at.run(timeout=30)

    assert not at.exception, f"App raised exception on boot: {at.exception}"
    assert len(at.sidebar.radio) >= 1
    nav_radio = at.sidebar.radio[0]
    assert list(nav_radio.options) == EXPECTED_PAGES

    for page in EXPECTED_PAGES:
        at.sidebar.radio[0].set_value(page)
        at.run(timeout=30)
        assert not at.exception, f"Page {page!r} raised exception: {at.exception}"


def test_rendered_ui_has_no_raw_snake_case_or_decimal_scores() -> None:
    """Scan visible UI widgets & dataframes across all 5 pages for raw snake_case or 0.xx scores."""
    at = AppTest.from_file(APP_PATH, default_timeout=30)
    at.run(timeout=30)
    assert not at.exception, f"App raised exception: {at.exception}"

    for page in EXPECTED_PAGES:
        at.sidebar.radio[0].set_value(page)
        at.run(timeout=30)
        assert not at.exception, f"Page {page!r} raised exception: {at.exception}"
        _assert_no_raw_tokens(at, page)


def test_recruitment_domain_boots_cleanly_and_passes_label_scan() -> None:
    """Switching to Recruitment renders all 7 pages cleanly with zero raw tokens."""
    at = AppTest.from_file(APP_PATH, default_timeout=30)
    at.run(timeout=30)
    assert not at.exception, f"App raised exception on boot: {at.exception}"

    assert len(at.sidebar.selectbox) >= 1
    at.sidebar.selectbox[0].set_value("Recruitment")
    at.run(timeout=30)
    assert not at.exception, f"Switching to Recruitment raised exception: {at.exception}"

    nav_radio = at.sidebar.radio[0]
    assert list(nav_radio.options) == EXPECTED_RECRUITMENT_PAGES

    for page in EXPECTED_RECRUITMENT_PAGES:
        at.sidebar.radio[0].set_value(page)
        at.run(timeout=30)
        assert not at.exception, f"[Recruitment] Page {page!r} raised exception: {at.exception}"
        _assert_no_raw_tokens(at, f"Recruitment/{page}")

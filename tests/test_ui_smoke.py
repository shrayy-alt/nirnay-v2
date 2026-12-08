"""Smoke and display-label scan tests for the 4-tab Streamlit UI in app.py."""

from __future__ import annotations

import re
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"

_SNAKE_CASE_RE = re.compile(r"\b[a-z]+_[a-z0-9_]+\b")
_RAW_DECISION_RE = re.compile(r"\bESCALATE_TO_HUMAN\b")
_RAW_DECIMAL_SCORE_RE = re.compile(r"(?<!\d)0\.\d{2,4}(?!\d)")
_HTML_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(text: str) -> str:
    return _HTML_TAG_RE.sub(" ", text)


def test_app_boots_cleanly_with_four_tabs() -> None:
    """App should boot with zero exceptions and render all four required tabs."""
    at = AppTest.from_file(APP_PATH, default_timeout=30)
    at.run(timeout=30)

    assert not at.exception, f"App raised exception: {at.exception}"

    tab_labels = [tab.label for tab in at.tabs]
    assert tab_labels == ["Decide", "Audit Trail", "Outcome & Learning", "Dashboard"]


def test_rendered_ui_has_no_raw_snake_case_or_decimal_scores() -> None:
    """Scan visible UI widgets & dataframes for raw snake_case or 0.xx scores (excluding JSON/code)."""
    at = AppTest.from_file(APP_PATH, default_timeout=30)
    at.run(timeout=30)
    assert not at.exception, f"App raised exception: {at.exception}"

    visible_texts: list[str] = []
    for metric in at.metric:
        visible_texts.extend([str(metric.label), str(metric.value), str(metric.delta or "")])
    for block in [*at.markdown, *at.caption, *at.success, *at.info, *at.warning, *at.error]:
        visible_texts.append(_strip_html(str(block.value)))

    for df_widget in at.dataframe:
        df = df_widget.value
        for col in df.columns:
            col_name = str(col)
            # Numeric percentage columns are formatted by st.column_config.NumberColumn(format="percent")
            for val in df[col].tolist():
                if isinstance(val, str):
                    visible_texts.append(val)

    for text in visible_texts:
        assert not _SNAKE_CASE_RE.search(text), f"Raw snake_case found in UI text: {text!r}"
        assert not _RAW_DECISION_RE.search(text), f"Raw decision enum found in UI text: {text!r}"
        assert not _RAW_DECIMAL_SCORE_RE.search(text), f"Raw 0.xx score found in UI text: {text!r}"

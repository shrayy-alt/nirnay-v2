"""Smoke tests for the 4-tab Streamlit UI in app.py."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def test_app_boots_cleanly_with_four_tabs() -> None:
    """App should boot with zero exceptions and render all four required tabs."""
    at = AppTest.from_file(APP_PATH, default_timeout=30)
    at.run(timeout=30)

    assert not at.exception, f"App raised exception: {at.exception}"

    tab_labels = [tab.label for tab in at.tabs]
    assert tab_labels == ["Decide", "Audit Trail", "Outcome & Learning", "Dashboard"]

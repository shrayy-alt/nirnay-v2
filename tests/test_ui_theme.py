from __future__ import annotations

from unittest.mock import patch

import pytest


def test_tokens_contain_required_colors():
    from ui.theme import TOKENS

    assert isinstance(TOKENS, dict)
    assert TOKENS["accent"] == "#F58A07"
    assert TOKENS["ink"] == "#111827"
    assert TOKENS["muted"] == "#6B7280"
    assert TOKENS["success"] == "#16A34A"
    assert TOKENS["danger"] == "#EF4444"
    assert TOKENS["warning"] == "#F59E0B"
    assert TOKENS["bg_start"] == "#FFF9F0"
    assert TOKENS["bg_end"] == "#FDEBD2"


def test_theme_css_contains_required_rules():
    from ui.theme import THEME_CSS

    assert isinstance(THEME_CSS, str)
    required_snippets = [
        "https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap",
        "Plus Jakarta Sans",
        "system-ui, sans-serif",
        '[data-testid="stAppViewContainer"]',
        "linear-gradient(135deg, #FFF9F0 0%, #FDEBD2 100%)",
        ".tc-card",
        "border-radius: 20px",
        ".tc-dark-card",
        "linear-gradient(135deg, #12141C 0%, #1E222D 100%)",
        ".tc-chip-green",
        ".tc-chip-red",
        ".tc-chip-amber",
        ".tc-chip-neutral",
        ".tc-badge",
        "#MainMenu",
        "footer",
        '[data-testid="stHeader"]',
        'section[data-testid="stSidebar"]',
        "240px",
        '[data-testid="stVerticalBlockBorderWrapper"]',
        "#111827",
        "#F58A07",
    ]
    for snippet in required_snippets:
        assert snippet in THEME_CSS, f"Missing CSS snippet: {snippet}"


@pytest.mark.parametrize(
    ("hour", "expected_prefix"),
    [
        (0, "Good morning"),
        (8, "Good morning"),
        (11, "Good morning"),
        (12, "Good afternoon"),
        (14, "Good afternoon"),
        (16, "Good afternoon"),
        (17, "Good evening"),
        (21, "Good evening"),
        (23, "Good evening"),
    ],
)
def test_get_greeting_time_of_day(hour: int, expected_prefix: str):
    from ui.theme import get_greeting

    assert get_greeting("Priya", hour=hour) == f"{expected_prefix}, Priya"


def test_get_greeting_defaults():
    from ui.theme import get_greeting

    result = get_greeting()
    assert result.startswith(("Good morning, ", "Good afternoon, ", "Good evening, "))
    assert result.endswith("Analyst")
    assert get_greeting("   ", hour=9) == "Good morning, Analyst"


def test_inject_theme_calls_st_markdown():
    from ui import theme

    with patch.object(theme.st, "markdown") as mock_markdown:
        theme.inject_theme()

    mock_markdown.assert_called_once_with(
        f"<style>{theme.THEME_CSS}</style>",
        unsafe_allow_html=True,
    )

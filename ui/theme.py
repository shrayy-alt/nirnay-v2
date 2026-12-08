"""FinFlow-inspired design tokens, single CSS string, and greeting helpers for TrustChain AI."""

from __future__ import annotations

from datetime import datetime

import streamlit as st

TOKENS: dict[str, str] = {
    "font_family": "'Plus Jakarta Sans', system-ui, sans-serif",
    "bg_start": "#FFF9F0",
    "bg_end": "#FDEBD2",
    "card_bg": "#FFFFFF",
    "dark_start": "#12141C",
    "dark_end": "#1E222D",
    "accent": "#F58A07",
    "ink": "#111827",
    "muted": "#6B7280",
    "success": "#16A34A",
    "danger": "#EF4444",
    "warning": "#F59E0B",
    "radius": "20px",
    "shadow": "0 4px 24px rgba(17,24,39,0.06)",
    "dark_shadow": "0 4px 24px rgba(17,24,39,0.12)",
}

THEME_CSS: str = f"""
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

html, body, [class*="css"], [data-testid="stAppViewContainer"] {{
    font-family: {TOKENS["font_family"]};
    color: {TOKENS["ink"]};
}}

[data-testid="stAppViewContainer"] {{
    background: linear-gradient(135deg, {TOKENS["bg_start"]} 0%, {TOKENS["bg_end"]} 100%);
}}

/* Hide Streamlit chrome while keeping sidebar toggle reachable */
#MainMenu {{visibility: hidden;}}
footer {{visibility: hidden;}}
[data-testid="stToolbarActions"], [data-testid="stAppDeployButton"] {{display: none;}}
[data-testid="stHeader"] {{background: transparent !important; height: 2.5rem;}}

/* Main block spacing */
.main .block-container {{
    padding-top: 1.5rem;
    padding-bottom: 2rem;
    max-width: 1400px;
}}

/* 240px white sidebar */
section[data-testid="stSidebar"] {{
    width: 240px !important;
    min-width: 240px !important;
    background: {TOKENS["card_bg"]};
    border-right: 1px solid rgba(17, 24, 39, 0.06);
}}

@media (min-width: 768px) {{
    section[data-testid="stSidebar"] {{
        display: flex !important;
        visibility: visible !important;
        transform: none !important;
    }}
}}

section[data-testid="stSidebar"] [data-testid="stSidebarContent"] {{
    padding: 1.25rem 1rem;
}}

/* Sidebar radio nav pills */
section[data-testid="stSidebar"] div[role="radiogroup"] {{
    gap: 6px;
}}

section[data-testid="stSidebar"] div[role="radiogroup"] label {{
    display: flex;
    align-items: center;
    padding: 10px 14px;
    border-radius: 12px;
    font-size: 0.9rem;
    font-weight: 600;
    color: {TOKENS["muted"]};
    cursor: pointer;
    transition: background 0.15s ease, color 0.15s ease;
    margin: 0;
}}

section[data-testid="stSidebar"] div[role="radiogroup"] label > div:first-child {{
    display: none;
}}

section[data-testid="stSidebar"] div[role="radiogroup"] label:hover {{
    background: rgba(17, 24, 39, 0.04);
    color: {TOKENS["ink"]};
}}

section[data-testid="stSidebar"] div[role="radiogroup"] label[aria-checked="true"],
section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) {{
    background: {TOKENS["ink"]};
    color: #FFFFFF;
}}

section[data-testid="stSidebar"] div[role="radiogroup"] label[aria-checked="true"] p,
section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) p {{
    color: #FFFFFF !important;
}}

/* Card surfaces */
.tc-card {{
    background: {TOKENS["card_bg"]};
    border-radius: {TOKENS["radius"]};
    box-shadow: {TOKENS["shadow"]};
    padding: 20px;
    border: none;
}}

.tc-dark-card {{
    background: linear-gradient(135deg, {TOKENS["dark_start"]} 0%, {TOKENS["dark_end"]} 100%);
    color: #FFFFFF;
    border-radius: {TOKENS["radius"]};
    box-shadow: {TOKENS["dark_shadow"]};
    padding: 20px;
    border: none;
}}

/* Seamless Streamlit container cards (for Plotly charts and tables) */
[data-testid="stVerticalBlockBorderWrapper"] {{
    background: {TOKENS["card_bg"]};
    border-radius: {TOKENS["radius"]};
    box-shadow: {TOKENS["shadow"]};
    padding: 20px;
    border: none !important;
}}

/* Delta chips & status badges */
.tc-chip-green,
.tc-chip-red,
.tc-chip-amber,
.tc-chip-neutral,
.tc-badge {{
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 3px 10px;
    border-radius: 999px;
    font-size: 0.75rem;
    font-weight: 600;
    line-height: 1.4;
    white-space: nowrap;
}}

.tc-chip-green {{
    background: rgba(22, 163, 74, 0.12);
    color: {TOKENS["success"]};
}}

.tc-chip-red {{
    background: rgba(239, 68, 68, 0.12);
    color: {TOKENS["danger"]};
}}

.tc-chip-amber {{
    background: rgba(245, 158, 11, 0.14);
    color: {TOKENS["warning"]};
}}

.tc-chip-neutral {{
    background: rgba(107, 114, 128, 0.12);
    color: {TOKENS["muted"]};
}}

.tc-badge {{
    background: rgba(245, 138, 7, 0.14);
    color: {TOKENS["accent"]};
}}

/* Accent buttons */
.stButton > button[kind="primary"] {{
    background-color: {TOKENS["accent"]};
    border-color: {TOKENS["accent"]};
    color: #FFFFFF;
    border-radius: 12px;
    font-weight: 600;
}}

.stButton > button[kind="primary"]:hover {{
    background-color: #DC7A06;
    border-color: #DC7A06;
}}
"""


def inject_theme() -> None:
    """Inject the single TrustChain FinFlow CSS stylesheet into the Streamlit page."""
    st.markdown(f"<style>{THEME_CSS}</style>", unsafe_allow_html=True)


def get_greeting(user_name: str = "Analyst", hour: int | None = None) -> str:
    """Return a time-aware greeting for the given user name and hour."""
    current_hour = datetime.now().hour if hour is None else hour
    if current_hour < 12:
        period = "Good morning"
    elif current_hour < 17:
        period = "Good afternoon"
    else:
        period = "Good evening"
    display_name = user_name.strip() or "Analyst"
    return f"{period}, {display_name}"

"""Reusable FinFlow-inspired card, chart, and SVG visual primitives for Nirnay."""

from __future__ import annotations

import html
import math
from typing import Any

import plotly.graph_objects as go

from ui.format import percent
from ui.labels import value_label
from ui.theme import TOKENS

_BADGE_TONES: dict[str, tuple[str, str]] = {
    "green": ("#DCFCE7", "#16A34A"),
    "red": ("#FEE2E2", "#EF4444"),
    "amber": ("#FEF3C7", "#F59E0B"),
    "neutral": ("#F3F4F6", "#6B7280"),
}

_DECISION_TONES: dict[str, str] = {
    "APPROVE": "green",
    "REJECT": "red",
    "ESCALATE_TO_HUMAN": "amber",
    "RECOMMENDED": "green",
    "NOT_RECOMMENDED": "red",
    "NEEDS_REVIEW": "amber",
}


def _esc(text: Any) -> str:
    return html.escape(str(text or ""), quote=True)


def _clamp01(value: float | int | None) -> float:
    if value is None or isinstance(value, bool):
        return 0.0
    try:
        num = float(value)
    except (TypeError, ValueError):
        return 0.0
    if math.isnan(num) or math.isinf(num):
        return 0.0
    return max(0.0, min(1.0, num))


def sparkline_svg(
    values: list[float],
    color: str = "#F58A07",
    width: int = 220,
    height: int = 44,
) -> str:
    """Return a clean inline SVG smooth sparkline path, safe for empty or single-point lists."""
    w = max(40, int(width))
    h = max(20, int(height))
    safe_color = _esc(color)
    clean_vals = [float(v) for v in values if v is not None and not math.isnan(float(v))]

    if len(clean_vals) < 2:
        mid_y = h / 2.0
        dot = (
            f'<circle cx="{w / 2.0:.1f}" cy="{mid_y:.1f}" r="3" fill="{safe_color}" />'
            if len(clean_vals) == 1
            else ""
        )
        return (
            f'<svg viewBox="0 0 {w} {h}" width="100%" height="{h}" '
            f'xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="none">'
            f'<path d="M 4 {mid_y:.1f} L {w - 4} {mid_y:.1f}" '
            f'fill="none" stroke="{safe_color}" stroke-width="2" '
            f'stroke-linecap="round" stroke-opacity="0.6" />'
            f"{dot}</svg>"
        )

    pad_x = 4.0
    pad_y = 6.0
    min_v = min(clean_vals)
    max_v = max(clean_vals)
    span = max_v - min_v
    step_x = (w - 2 * pad_x) / (len(clean_vals) - 1)

    pts: list[tuple[float, float]] = []
    for idx, val in enumerate(clean_vals):
        x = pad_x + idx * step_x
        if span == 0:
            y = h / 2.0
        else:
            norm = (val - min_v) / span
            y = (h - pad_y) - norm * (h - 2 * pad_y)
        pts.append((x, y))

    d_parts = [f"M {pts[0][0]:.1f} {pts[0][1]:.1f}"]
    for i in range(len(pts) - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        cx = (x0 + x1) / 2.0
        d_parts.append(f"C {cx:.1f} {y0:.1f}, {cx:.1f} {y1:.1f}, {x1:.1f} {y1:.1f}")
    path_d = " ".join(d_parts)

    last_x, last_y = pts[-1]
    return (
        f'<svg viewBox="0 0 {w} {h}" width="100%" height="{h}" '
        f'xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="none">'
        f'<path d="{path_d}" fill="none" stroke="{safe_color}" '
        f'stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" />'
        f'<circle cx="{last_x:.1f}" cy="{last_y:.1f}" r="3.5" fill="{safe_color}" />'
        f"</svg>"
    )


def badge(label: str, tone: str = "neutral") -> str:
    """Return pill badge HTML with tone-matched background and text colors."""
    bg, fg = _BADGE_TONES.get(tone, _BADGE_TONES["neutral"])
    return (
        f'<span class="tc-badge" style="background:{bg};color:{fg};'
        f'padding:3px 10px;border-radius:999px;font-size:0.75rem;'
        f'font-weight:600;display:inline-flex;align-items:center;white-space:nowrap;">'
        f"{_esc(label)}</span>"
    )


def kpi_card(
    title: str,
    value: str,
    subtitle: str = "",
    delta_text: str | None = None,
    delta_tone: str = "green",
    progress_ratio: float | None = None,
    progress_caption: str = "",
    tooltip: str = "",
    icon: str = "📊",
) -> str:
    """Return white .tc-card HTML with muted label, bold value, optional delta chip and progress bar."""
    title_attr = f' title="{_esc(tooltip)}"' if tooltip else ""
    delta_html = badge(delta_text, tone=delta_tone) if delta_text else ""
    subtitle_html = (
        f'<div style="font-size:0.82rem;color:{TOKENS["muted"]};margin-top:4px;">'
        f"{_esc(subtitle)}</div>"
        if subtitle
        else ""
    )

    progress_html = ""
    if progress_ratio is not None:
        pct = round(_clamp01(progress_ratio) * 100)
        caption_html = (
            f'<div style="font-size:0.75rem;color:{TOKENS["muted"]};margin-top:6px;">'
            f"{_esc(progress_caption)}</div>"
            if progress_caption
            else ""
        )
        progress_html = (
            f'<div style="margin-top:14px;">'
            f'<div style="height:7px;background:#F3F4F6;border-radius:999px;overflow:hidden;">'
            f'<div style="width:{pct}%;height:100%;background:{TOKENS["accent"]};'
            f'border-radius:999px;"></div></div>'
            f"{caption_html}</div>"
        )

    return (
        f'<div class="tc-card"{title_attr} style="min-height:152px;display:flex;'
        f'flex-direction:column;justify-content:space-between;">'
        f'<div>'
        f'<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">'
        f'<span style="font-size:0.85rem;font-weight:600;color:{TOKENS["muted"]};">'
        f"{_esc(icon)} {_esc(title)}</span>"
        f"{delta_html}"
        f"</div>"
        f'<div style="font-size:2rem;font-weight:800;color:{TOKENS["ink"]};'
        f'line-height:1.15;margin-top:10px;">{_esc(value)}</div>'
        f"{subtitle_html}"
        f"</div>"
        f"{progress_html}"
        f"</div>"
    )


def dark_card(
    title: str,
    value: str,
    subtitle: str = "",
    delta_text: str | None = None,
    delta_tone: str = "green",
    spark_values: list[float] | None = None,
    tooltip: str = "",
    icon: str = "🛡️",
) -> str:
    """Return .tc-dark-card HTML with orange SVG sparkline, delta chip, and tooltip."""
    title_attr = f' title="{_esc(tooltip)}"' if tooltip else ""
    delta_html = badge(delta_text, tone=delta_tone) if delta_text else ""
    subtitle_html = (
        f'<div style="font-size:0.82rem;color:rgba(255,255,255,0.68);margin-top:4px;">'
        f"{_esc(subtitle)}</div>"
        if subtitle
        else ""
    )
    spark_html = sparkline_svg(spark_values or [], color=TOKENS["accent"], width=220, height=40)

    return (
        f'<div class="tc-dark-card"{title_attr} style="min-height:152px;display:flex;'
        f'flex-direction:column;justify-content:space-between;">'
        f'<div>'
        f'<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">'
        f'<span style="font-size:0.85rem;font-weight:600;color:rgba(255,255,255,0.75);">'
        f"{_esc(icon)} {_esc(title)}</span>"
        f"{delta_html}"
        f"</div>"
        f'<div style="font-size:2rem;font-weight:800;color:#FFFFFF;'
        f'line-height:1.15;margin-top:10px;">{_esc(value)}</div>'
        f"{subtitle_html}"
        f"</div>"
        f'<div style="margin-top:10px;">{spark_html}</div>'
        f"</div>"
    )


def _step_marker(status: str) -> str:
    if status == "done":
        return (
            '<span style="width:20px;height:20px;border-radius:999px;background:#DCFCE7;'
            'color:#16A34A;display:inline-flex;align-items:center;justify-content:center;'
            'font-size:0.75rem;font-weight:700;flex-shrink:0;">✓</span>'
        )
    if status == "current":
        return (
            '<span style="width:20px;height:20px;border-radius:999px;'
            'border:2.5px solid #F58A07;background:#FFF7ED;display:inline-flex;'
            'align-items:center;justify-content:center;flex-shrink:0;">'
            '<span style="width:6px;height:6px;border-radius:999px;background:#F58A07;"></span>'
            "</span>"
        )
    return (
        '<span style="width:20px;height:20px;border-radius:999px;'
        'border:2px solid #D1D5DB;background:#F9FAFB;display:inline-block;'
        'flex-shrink:0;"></span>'
    )


def checklist(
    title: str,
    steps: list[dict[str, str]],
    completed_count: int,
    total_count: int = 8,
) -> str:
    """Return .tc-card HTML with '{completed} of {total} Done' chip, progress bar, and step list."""
    pct = round((completed_count / total_count) * 100) if total_count > 0 else 0
    pct = max(0, min(100, pct))
    chip_text = f"{completed_count} of {total_count} Done"

    rows_html: list[str] = []
    for step in steps:
        status = str(step.get("status") or "pending")
        label = _esc(step.get("label") or "")
        text_color = (
            TOKENS["ink"]
            if status in ("done", "current")
            else TOKENS["muted"]
        )
        weight = "600" if status == "current" else "500"
        rows_html.append(
            f'<div style="display:flex;align-items:center;gap:10px;padding:6px 0;">'
            f"{_step_marker(status)}"
            f'<span style="font-size:0.86rem;font-weight:{weight};color:{text_color};">'
            f"{label}</span></div>"
        )

    steps_block = "".join(rows_html) if rows_html else (
        f'<div style="font-size:0.85rem;color:{TOKENS["muted"]};">No checklist steps available.</div>'
    )

    return (
        f'<div class="tc-card">'
        f'<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">'
        f'<span style="font-size:1rem;font-weight:700;color:{TOKENS["ink"]};">{_esc(title)}</span>'
        f'<span style="background:#FEF3C7;color:#F58A07;padding:3px 10px;border-radius:999px;'
        f'font-size:0.75rem;font-weight:700;white-space:nowrap;">{_esc(chip_text)}</span>'
        f"</div>"
        f'<div style="height:6px;background:#F3F4F6;border-radius:999px;'
        f'overflow:hidden;margin:12px 0 10px 0;">'
        f'<div style="width:{pct}%;height:100%;background:{TOKENS["accent"]};'
        f'border-radius:999px;"></div></div>'
        f"{steps_block}"
        f"</div>"
    )


def donut(total_errors: int, top_categories: list[dict[str, Any]]) -> go.Figure:
    """Return a Plotly thin donut chart with transparent background and center error count."""
    palette = ["#111827", "#F58A07", "#D1D5DB"]

    if total_errors <= 0 or not top_categories:
        fig = go.Figure(
            data=[
                go.Pie(
                    labels=["No Errors"],
                    values=[1],
                    hole=0.68,
                    marker=dict(colors=["#D1D5DB"]),
                    textinfo="none",
                    hoverinfo="skip",
                    showlegend=False,
                )
            ]
        )
    else:
        labels = [
            str(cat.get("label") or value_label(cat.get("category")))
            for cat in top_categories
        ]
        values = [max(0, int(cat.get("count") or 0)) for cat in top_categories]
        colors = [palette[i % len(palette)] for i in range(len(values))]
        fig = go.Figure(
            data=[
                go.Pie(
                    labels=labels,
                    values=values,
                    hole=0.68,
                    marker=dict(colors=colors),
                    textinfo="none",
                    hovertemplate="%{label}: %{value} (%{percent})<extra></extra>",
                    sort=False,
                )
            ]
        )

    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(t=10, b=10, l=10, r=10),
        height=230,
        showlegend=bool(total_errors > 0 and top_categories),
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.05,
            xanchor="center",
            x=0.5,
            font=dict(size=11, color=TOKENS["muted"]),
        ),
        annotations=[
            dict(
                text=f"<b>{int(total_errors)}</b><br><span style='font-size:12px;color:#6B7280'>Errors</span>",
                x=0.5,
                y=0.5,
                font=dict(size=22, color=TOKENS["ink"]),
                showarrow=False,
            )
        ],
    )
    return fig


def evidence_sources_card(sources: list[dict[str, Any]]) -> str:
    """Return .tc-dark-card HTML listing each evidence source with whole-% reliability and bar."""
    if not sources:
        body = (
            '<div style="font-size:0.85rem;color:rgba(255,255,255,0.68);margin-top:10px;">'
            "No evidence sources tracked yet.</div>"
        )
    else:
        rows: list[str] = []
        for src in sources:
            raw_name = src.get("source_name")
            label = str(src.get("label") or value_label(raw_name))
            rel = _clamp01(src.get("reliability"))
            pct_str = percent(rel)
            bar_pct = round(rel * 100)
            rows.append(
                f'<div style="margin-top:12px;">'
                f'<div style="display:flex;justify-content:space-between;align-items:center;'
                f'font-size:0.84rem;margin-bottom:5px;">'
                f'<span style="color:#FFFFFF;font-weight:500;">{_esc(label)}</span>'
                f'<span style="color:#F58A07;font-weight:700;">{_esc(pct_str)}</span>'
                f"</div>"
                f'<div style="height:6px;background:rgba(255,255,255,0.12);border-radius:999px;overflow:hidden;">'
                f'<div style="width:{bar_pct}%;height:100%;background:{TOKENS["accent"]};'
                f'border-radius:999px;"></div></div></div>'
            )
        body = "".join(rows)

    return (
        f'<div class="tc-dark-card">'
        f'<div style="font-size:1rem;font-weight:700;color:#FFFFFF;">Evidence Source Reliability</div>'
        f'<div style="font-size:0.78rem;color:rgba(255,255,255,0.65);margin-top:2px;">'
        f"Bayesian Beta trust scores</div>"
        f"{body}"
        f"</div>"
    )


def list_row(
    case_id: str,
    applicant_name: str,
    decision: str,
    decision_label: str,
    confidence_pct: str,
    relative_time_str: str,
    subtitle_extra: str | None = None,
    match_pct: str | None = None,
) -> str:
    """Return clean HTML row for Recent Decisions."""
    tone = _DECISION_TONES.get(decision, "neutral")
    decision_badge = badge(decision_label, tone=tone)
    sub_parts = [_esc(case_id)]
    if subtitle_extra:
        sub_parts.append(_esc(subtitle_extra))
    sub_parts.append(_esc(relative_time_str))
    sub_line = " · ".join(sub_parts)
    match_html = (
        f'<span style="font-size:0.8rem;font-weight:600;color:{TOKENS["muted"]};">'
        f"{_esc(match_pct)}</span>"
        if match_pct
        else ""
    )
    return (
        f'<div style="display:flex;align-items:center;justify-content:space-between;gap:12px;'
        f'padding:10px 0;border-bottom:1px solid rgba(17,24,39,0.06);">'
        f'<div style="min-width:0;">'
        f'<div style="font-size:0.9rem;font-weight:600;color:{TOKENS["ink"]};">'
        f"{_esc(applicant_name)}</div>"
        f'<div style="font-size:0.76rem;color:{TOKENS["muted"]};">'
        f"{sub_line}</div>"
        f"</div>"
        f'<div style="display:flex;align-items:center;gap:10px;flex-shrink:0;">'
        f"{match_html}"
        f"{decision_badge}"
        f'<span style="font-size:0.88rem;font-weight:700;color:{TOKENS["ink"]};'
        f'min-width:38px;text-align:right;">{_esc(confidence_pct)}</span>'
        f"</div></div>"
    )


def confidence_ring(confidence: float, label: str = "Calibrated Confidence") -> str:
    """Return clean inline SVG circular ring for Page 2 ('New Decision')."""
    clamped = _clamp01(confidence)
    pct_str = percent(clamped)
    radius = 46.0
    circumference = 2.0 * math.pi * radius
    offset = circumference * (1.0 - clamped)

    return (
        f'<div style="display:flex;flex-direction:column;align-items:center;justify-content:center;padding:8px;">'
        f'<svg width="124" height="124" viewBox="0 0 124 124" xmlns="http://www.w3.org/2000/svg">'
        f'<circle cx="62" cy="62" r="{radius:.0f}" fill="none" stroke="#F3F4F6" stroke-width="10" />'
        f'<circle cx="62" cy="62" r="{radius:.0f}" fill="none" stroke="{TOKENS["accent"]}" '
        f'stroke-width="10" stroke-linecap="round" '
        f'stroke-dasharray="{circumference:.2f}" stroke-dashoffset="{offset:.2f}" '
        f'transform="rotate(-90 62 62)" />'
        f'<text x="62" y="66" text-anchor="middle" font-size="22" font-weight="800" '
        f'fill="{TOKENS["ink"]}">{_esc(pct_str)}</text>'
        f"</svg>"
        f'<div style="font-size:0.82rem;font-weight:600;color:{TOKENS["muted"]};margin-top:4px;">'
        f"{_esc(label)}</div>"
        f"</div>"
    )

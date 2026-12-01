"""SVG charts and icons for PDF-safe STEAM report rendering."""

from __future__ import annotations

import base64
import io
import math
from typing import Any

from PIL import Image, ImageDraw


def _esc(text: str) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _polar(cx: float, cy: float, r: float, deg: float) -> tuple[float, float]:
    rad = math.radians(deg)
    return cx + r * math.cos(rad), cy + r * math.sin(rad)


def donut_svg(
    segments: list[dict[str, Any]],
    size: int = 130,
    center_html: str | None = None,
) -> str:
    """Donut chart as inline SVG (wkhtmltopdf-safe)."""
    if not segments:
        segments = [{"percent": 100, "color": "#E8EEF7"}]

    cx = cy = 50
    ro, ri = 46, 28
    start = -90
    paths: list[str] = []
    labels: list[str] = []

    for seg in segments:
        pct = max(0, seg.get("percent", 0))
        if pct <= 0:
            continue
        sweep = pct / 100 * 360
        if sweep >= 359.99:
            paths.append(
                f'<circle cx="{cx}" cy="{cy}" r="{ro}" fill="{seg["color"]}"/>'
            )
            start = -90
            continue

        end = start + sweep
        large = 1 if sweep > 180 else 0
        x1, y1 = _polar(cx, cy, ro, start)
        x2, y2 = _polar(cx, cy, ro, end)
        x3, y3 = _polar(cx, cy, ri, end)
        x4, y4 = _polar(cx, cy, ri, start)
        d = (
            f"M {x1:.2f} {y1:.2f} A {ro} {ro} 0 {large} 1 {x2:.2f} {y2:.2f} "
            f"L {x3:.2f} {y3:.2f} A {ri} {ri} 0 {large} 0 {x4:.2f} {y4:.2f} Z"
        )
        paths.append(f'<path d="{d}" fill="{seg["color"]}"/>')
        # Percentage labels inside each donut segment.
        # Draw percentage labels only on major slices (>= 5%) and exclude "Others"
        if pct >= 5 and seg.get("name") != "Others":
            mid = start + sweep / 2
            lx, ly = _polar(cx, cy, (ro + ri) / 2, mid)
            labels.append(
                f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle" '
                f'font-size="5.8" font-weight="700" fill="#ffffff">{int(round(pct))}%</text>'
            )
        start = end

    center = ""
    if center_html:
        lines = [ln.strip() for ln in center_html.replace("<br>", "\n").split("\n") if ln.strip()]
        if not lines:
            lines = [center_html]
        fs = 7.5 if size >= 120 else 6.5
        start_y = cy - (len(lines) - 1) * 4.5
        for i, line in enumerate(lines[:3]):
            center += (
                f'<text x="{cx}" y="{start_y + i * 9:.1f}" text-anchor="middle" '
                f'font-size="{fs}" font-weight="700" fill="#0b2d52">{_esc(line)}</text>'
            )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 100 100" style="display:block;">'
        f'{"".join(paths)}'
        f'{"".join(labels)}'
        f'<circle cx="{cx}" cy="{cy}" r="{ri - 1}" fill="#fff"/>'
        f"{center}"
        f"</svg>"
    )


def pie_svg(
    segments: list[dict[str, Any]],
    size: int = 130,
) -> str:
    """Solid pie chart (no inner hole) — visually distinct from the donut charts."""
    if not segments:
        segments = [{"percent": 100, "color": "#E8EEF7"}]

    cx = cy = 50
    r = 46
    start = -90
    paths: list[str] = []
    labels: list[str] = []

    for seg in segments:
        pct = max(0, seg.get("percent", 0))
        if pct <= 0:
            continue
        sweep = pct / 100 * 360
        if sweep >= 359.99:
            paths.append(
                f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{seg["color"]}"/>'
            )
            start = -90
            continue

        end = start + sweep
        large = 1 if sweep > 180 else 0
        x1, y1 = _polar(cx, cy, r, start)
        x2, y2 = _polar(cx, cy, r, end)
        d = (
            f"M {cx} {cy} L {x1:.2f} {y1:.2f} "
            f"A {r} {r} 0 {large} 1 {x2:.2f} {y2:.2f} Z"
        )
        paths.append(f'<path d="{d}" fill="{seg["color"]}" stroke="#ffffff" stroke-width="1.2"/>')
        if pct >= 4:
            mid = start + sweep / 2
            lx, ly = _polar(cx, cy, r * 0.62, mid)
            labels.append(
                f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle" '
                f'font-size="9" font-weight="700" fill="#ffffff">{int(round(pct))}%</text>'
            )
        start = end

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 100 100" style="display:block;">'
        f'{"".join(paths)}'
        f'{"".join(labels)}'
        f"</svg>"
    )


def hex_photo_svg(data_uri: str, uid: str, width: int = 92, height: int = 100) -> str:
    """Single hexagonal student photo (PDF-safe SVG clip)."""
    if not data_uri:
        return ""
    hex_pts = "46,4 88,26 88,74 46,96 4,74 4,26"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{width}" height="{height}" viewBox="0 0 92 100" style="display:block;">'
        f'<defs><clipPath id="hex{uid}"><polygon points="{hex_pts}"/></clipPath></defs>'
        f'<image href="{data_uri}" x="0" y="0" width="92" height="100" '
        f'preserveAspectRatio="xMidYMid slice" clip-path="url(#hex{uid})"/>'
        f'<polygon points="{hex_pts}" fill="none" stroke="#ffffff" stroke-width="3.5"/>'
        f"</svg>"
    )


def _hex_image(uri: str, uid: str, hex_pts: str) -> str:
    return (
        f'<image href="{uri}" xlink:href="{uri}" x="0" y="0" width="92" height="100" '
        f'preserveAspectRatio="xMidYMid slice" clip-path="url(#hex{uid})"/>'
    )


def hex_photos_stack(s1: str, s2: str, s3: str) -> str:
    """
    Three overlapping hexagonal student photos (student1, student2, student3)
    arranged like the reference dashboard header.
    """
    slots = [("a", s1, 12, 0), ("b", s2, 0, 58), ("c", s3, 18, 116)]
    hex_pts = "46,4 88,26 88,74 46,96 4,74 4,26"
    w, h = 120, 200
    defs = []
    groups = []
    for uid, uri, ox, oy in slots:
        if not uri:
            continue
        defs.append(f'<clipPath id="hex{uid}"><polygon points="{hex_pts}"/></clipPath>')
        groups.append(
            f'<g transform="translate({ox},{oy})">'
            f"{_hex_image(uri, uid, hex_pts)}"
            f'<polygon points="{hex_pts}" fill="none" stroke="#ffffff" stroke-width="4"/>'
            f'<polygon points="{hex_pts}" fill="none" stroke="#0b2d52" stroke-width="1" opacity="0.2"/>'
            f"</g>"
        )
    if not groups:
        return ""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{w}" height="{h}" viewBox="0 0 110 200" style="display:block;margin:0 auto;">'
        f'<defs>{"".join(defs)}</defs>'
        f'{"".join(groups)}'
        f"</svg>"
    )


def cognospace_brand(logo_uri: str, company_name: str) -> str:
    """Company logo block with SVG fallback if image missing."""
    if logo_uri:
        return (
            f'<table width="100%" cellspacing="0" cellpadding="0">'
            f'<tr><td align="right" style="padding:0 4px 8px 0;">'
            f'<img src="{logo_uri}" alt="{_esc(company_name)}" '
            f'height="52" style="height:52px;width:auto;max-width:280px;display:block;" />'
            f"</td></tr></table>"
        )
    return (
        '<table width="100%" cellspacing="0"><tr><td align="right">'
        '<svg width="180" height="48" viewBox="0 0 180 48">'
        '<circle cx="24" cy="24" r="18" fill="#FF9800"/>'
        '<path fill="#333" d="M24 14a6 6 0 100 12 6 6 0 000-12zm-8 14c2 4 5 6 8 6s6-2 8-6" stroke="#333" fill="none"/>'
        '<text x="50" y="22" font-size="14" font-weight="700" fill="#E65100">CognoSpace</text>'
        '<text x="50" y="38" font-size="9" fill="#555">Experiential Learning</text>'
        "</svg></td></tr></table>"
    )


def _bar_gradient_defs(bar_chart: list[dict[str, Any]]) -> tuple[str, list[str]]:
    """Gradient fills per bar (wkhtmltopdf-safe solid + gradient)."""
    pairs = [
        ("#66BB6A", "#43A047"),
        ("#9CCC65", "#7CB342"),
        ("#FFCA28", "#FFA000"),
        ("#FFB74D", "#FB8C00"),
        ("#42A5F5", "#1E88E5"),
        ("#5C6BC0", "#3949AB"),
        ("#AB47BC", "#8E24AA"),
        ("#26C6DA", "#00ACC1"),
    ]
    defs: list[str] = []
    fills: list[str] = []
    for i, b in enumerate(bar_chart):
        c1 = b.get("color", pairs[i % len(pairs)][0])
        c2 = pairs[i % len(pairs)][1]
        gid = f"barG{i}"
        defs.append(
            f'<linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0%" stop-color="{c1}"/>'
            f'<stop offset="100%" stop-color="{c2}"/>'
            f"</linearGradient>"
        )
        fills.append(f"url(#{gid})")
    return "".join(defs), fills


def _get_orange_intensity(value: int, max_val: int) -> str:
    """Return orange color with intensity based on value (lighter for low, darker for high)."""
    if max_val == 0:
        return "#FFB74D"
    intensity = value / max_val
    # Light orange (#FFE0B2) to dark orange (#E65100)
    r = int(255 - (intensity * 50))
    g = int(224 - (intensity * 100))
    b = int(178 - (intensity * 178))
    return f"#{r:02x}{g:02x}{b:02x}"


def _get_red_intensity(value: int, max_val: int) -> str:
    """Return red color with intensity based on value (lighter for low, darker for high)."""
    if max_val == 0:
        return "#EF5350"
    intensity = value / max_val
    # Light red (#FFCDD2) to dark red (#B71C1C)
    r = int(255 - (intensity * 70))
    g = int(205 - (intensity * 180))
    b = int(210 - (intensity * 190))
    return f"#{r:02x}{g:02x}{b:02x}"


def bar_chart_svg(bar_chart: list[dict[str, Any]], width: int = 470, height: int = 205, max_value: int = None) -> str:
    if not bar_chart:
        return f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}"></svg>'

    max_val = max_value if max_value else max(b["value"] for b in bar_chart) or 1
    n_grades = len(bar_chart) // 3  # since three bars per grade
    pad_l, pad_b, pad_t = 30, 35, 28  # increased pad_b for legend
    chart_w = width - pad_l - 12
    chart_h = height - pad_b - pad_t
    bar_w = max(8, (chart_w / n_grades) * 0.24)  # two bars per grade: each ~24% of grade slot
    bar_gap = 0  # no gap between monthly and cumulative bar
    grade_gap = chart_w / n_grades  # gap between start of each grade's bars

    # Create gradient definitions for each bar
    grad_defs = []
    for i in range(len(bar_chart)):
        value = bar_chart[i]["value"]
        intensity = value / max_val if max_val > 0 else 0
        bar_type = i % 3  # 0=monthly, 1=cumulative, 2=planned

        if bar_type == 0:
            # Orange gradient (Monthly)
            light_r, light_g, light_b = 255, 200, 150
            dark_r, dark_g, dark_b = 255, 140, 0
        elif bar_type == 1:
            # Red gradient (Cumulative)
            light_r, light_g, light_b = 255, 180, 180
            dark_r, dark_g, dark_b = 220, 20, 20
        else:
            # Chambray-blue gradient (Planned for the Year)
            light_r, light_g, light_b = 180, 202, 230
            dark_r, dark_g, dark_b = 86, 130, 180
        
        gid = f"barGrad{i}"
        grad_defs.append(
            f'<linearGradient id="{gid}" x1="0" y1="1" x2="0" y2="0">'
            f'<stop offset="0%" stop-color="rgb({light_r},{light_g},{light_b})"/>'
            f'<stop offset="100%" stop-color="rgb({dark_r},{dark_g},{dark_b})"/>'
            f'</linearGradient>'
        )

    bars = []
    for i in range(0, len(bar_chart), 3):
        grade = bar_chart[i]["grade"]
        # First bar: monthly
        b_monthly = bar_chart[i]
        x_monthly = pad_l + (i // 3) * grade_gap
        h_monthly = (b_monthly["value"] / max_val) * chart_h if max_val else 0
        y_monthly = pad_t + chart_h - h_monthly
        fill_monthly = f"url(#barGrad{i})"
        # Second bar: cumulative
        b_cumulative = bar_chart[i + 1]
        x_cumulative = x_monthly + bar_w + bar_gap
        h_cumulative = (b_cumulative["value"] / max_val) * chart_h if max_val else 0
        y_cumulative = pad_t + chart_h - h_cumulative
        fill_cumulative = f"url(#barGrad{i + 1})"
        # Third bar: full-year planned target
        b_planned = bar_chart[i + 2]
        x_planned = x_cumulative + bar_w + bar_gap
        h_planned = (b_planned["value"] / max_val) * chart_h if max_val else 0
        y_planned = pad_t + chart_h - h_planned
        fill_planned = f"url(#barGrad{i + 2})"

        bars.append(
            f'<rect x="{x_monthly:.1f}" y="{y_monthly:.1f}" width="{bar_w:.1f}" height="{max(h_monthly, 3):.1f}" '
            f'fill="{fill_monthly}" rx="4" stroke="#ffffff" stroke-width="0.5"/>'
            f'<text x="{x_monthly + bar_w/2:.1f}" y="{max(y_monthly - 2, pad_t + 10):.1f}" text-anchor="middle" '
            f'font-size="10" font-weight="700" fill="#0b2d52">{b_monthly["value"]}</text>'
            f'<rect x="{x_cumulative:.1f}" y="{y_cumulative:.1f}" width="{bar_w:.1f}" height="{max(h_cumulative, 3):.1f}" '
            f'fill="{fill_cumulative}" rx="4" stroke="#ffffff" stroke-width="0.5"/>'
            f'<text x="{x_cumulative + bar_w/2:.1f}" y="{max(y_cumulative - 2, pad_t + 10):.1f}" text-anchor="middle" '
            f'font-size="10" font-weight="700" fill="#0b2d52">{b_cumulative["value"]}</text>'
            f'<rect x="{x_planned:.1f}" y="{y_planned:.1f}" width="{bar_w:.1f}" height="{max(h_planned, 3):.1f}" '
            f'fill="{fill_planned}" rx="4" stroke="#ffffff" stroke-width="0.5"/>'
            f'<text x="{x_planned + bar_w/2:.1f}" y="{max(y_planned - 2, pad_t + 10):.1f}" text-anchor="middle" '
            f'font-size="10" font-weight="700" fill="#0b2d52">{b_planned["value"]}</text>'
            # Grade label centered below all three bars
            f'<text x="{x_monthly + (bar_w * 1.5) + bar_gap:.1f}" y="{height - 12}" text-anchor="middle" '
            f'font-size="10" font-weight="600" fill="#5a6b7d">{_esc(grade)}</text>'
        )

    grid = []
    for tick in range(0, 5):
        gy = pad_t + chart_h - (tick / 4) * chart_h
        val = int(max_val * tick / 4)
        grid.append(
            f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{width - 8}" y2="{gy:.1f}" '
            f'stroke="#dde5ef" stroke-width="1"/>'
            f'<text x="{pad_l - 5}" y="{gy + 4:.1f}" text-anchor="end" '
            f'font-size="10" fill="#8899aa">{val}</text>'
        )

    # Legend
    legend = []
    legend_x = pad_l
    legend_y = 8
    # Monthly (orange)
    legend.append(
        f'<rect x="{legend_x}" y="{legend_y}" width="10" height="10" fill="#FF9800" rx="2"/>'
        f'<text x="{legend_x + 15}" y="{legend_y + 8}" font-size="11" fill="#5a6b7d">Monthly</text>'
    )
    # Cumulative (red)
    legend_x2 = legend_x + 85
    legend.append(
        f'<rect x="{legend_x2}" y="{legend_y}" width="10" height="10" fill="#DC1414" rx="2"/>'
        f'<text x="{legend_x2 + 15}" y="{legend_y + 8}" font-size="11" fill="#5a6b7d">Cumulative</text>'
    )

    legend_x3 = legend_x2 + 100
    legend.append(
        f'<rect x="{legend_x3}" y="{legend_y}" width="10" height="10" fill="#4E73A8" rx="2"/>'
        f'<text x="{legend_x3 + 15}" y="{legend_y + 8}" font-size="11" fill="#5a6b7d">Planned (Year)</text>'
    )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" style="display:block;">'
        f"<defs>{''.join(grad_defs)}</defs>"
        f'<text x="10" y="{height/2:.0f}" font-size="10" fill="#5a6b7d" '
        f'transform="rotate(-90 10 {height/2:.0f})" text-anchor="middle">No. of Activities</text>'
        f'{"".join(grid)}'
        f'<line x1="{pad_l}" y1="{pad_t + chart_h}" x2="{width - 8}" '
        f'y2="{pad_t + chart_h}" stroke="#b0bec5" stroke-width="1.5"/>'
        f'{"".join(bars)}'
        f'{"".join(legend)}'
        f"</svg>"
    )


def line_chart_svg(monthly: dict[str, Any], width: int = 470, height: int = 200) -> str:
    labels = monthly["labels"]
    sessions = monthly["sessions"]
    cumulative_sessions = monthly.get("cumulative_sessions", [])
    last_month_idx = monthly.get("last_month_idx", len(labels)-1)
    max_v = monthly.get("max_value") or (max(sessions or [0]) if sessions else 1)

    pad_l, pad_r, pad_t, pad_b = 32, 12, 34, 26
    cw = width - pad_l - pad_r
    ch = height - pad_t - pad_b
    n = len(labels) - 1 if len(labels) > 1 else 1

    def series_points(values: list[int], up_to_idx: int = None) -> str:
        pts = []
        end_idx = up_to_idx if up_to_idx is not None else len(values)-1
        for i, v in enumerate(values):
            if i > end_idx:
                break
            x = pad_l + (i / n) * cw
            y = pad_t + ch - (v / max_v) * ch
            pts.append(f"{x:.1f},{y:.1f}")
        return " ".join(pts)

    def markers(values: list[int], color: str, up_to_idx: int = None) -> str:
        m = []
        end_idx = up_to_idx if up_to_idx is not None else len(values)-1
        for i, v in enumerate(values):
            if i > end_idx:
                break
            x = pad_l + (i / n) * cw
            y = pad_t + ch - (v / max_v) * ch
            m.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{color}" '
                f'stroke="#fff" stroke-width="1"/>'
            )
        return "".join(m)

    def number_labels(values: list[int], color: str, up_to_idx: int = None) -> str:
        lbls = []
        end_idx = up_to_idx if up_to_idx is not None else len(values)-1
        for i, v in enumerate(values):
            if i > end_idx:
                break
            x = pad_l + (i / n) * cw
            y = pad_t + ch - (v / max_v) * ch
            lbls.append(
                f'<text x="{x:.1f}" y="{y - 8:.1f}" text-anchor="middle" '
                f'font-size="9" font-weight="700" fill="{color}">{v}</text>'
            )
        return "".join(lbls)

    month_labels = ""
    for i, lbl in enumerate(labels):
        x = pad_l + (i / n) * cw
        month_labels += (
            f'<text x="{x:.1f}" y="{height - 6}" text-anchor="middle" '
            f'font-size="9" fill="#5a6b7d">{lbl}</text>'
        )

    grid = []
    for tick in range(0, 5):
        gy = pad_t + ch - (tick / 4) * ch
        val = int(round(max_v * tick / 4))
        grid.append(
            f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{width - pad_r}" y2="{gy:.1f}" '
            f'stroke="#eef2f7" stroke-width="1"/>'
            f'<text x="{pad_l - 3}" y="{gy + 3:.1f}" text-anchor="end" '
            f'font-size="9" fill="#8899aa">{val}</text>'
        )

    sess_pts = series_points(sessions, up_to_idx=last_month_idx)
    cum_pts = series_points(cumulative_sessions, up_to_idx=last_month_idx)

    def area_fill(points: str, color: str) -> str:
        if not points.strip():
            return ""
        first = points.split()[0]
        last = points.split()[-1]
        lx = last.split(",")[0]
        base_y = pad_t + ch
        return (
            f'<polygon points="{first} {points} {lx},{base_y:.1f} {first.split(",")[0]},{base_y:.1f}" '
            f'fill="{color}" fill-opacity="0.12" stroke="none"/>'
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" style="display:block;">'
        f'{"".join(grid)}'
        f"{area_fill(sess_pts, '#f39c12')}"
        f'<polyline fill="none" stroke="#f39c12" stroke-width="2.5" points="{sess_pts}"/>'
        f'{markers(sessions, "#f39c12", up_to_idx=last_month_idx)}'
        f'{number_labels(sessions, "#f39c12", up_to_idx=last_month_idx)}'
        f'<polyline fill="none" stroke="#1E88E5" stroke-width="2.5" points="{cum_pts}"/>'
        f'{markers(cumulative_sessions, "#1E88E5", up_to_idx=last_month_idx)}'
        f'{number_labels(cumulative_sessions, "#1E88E5", up_to_idx=last_month_idx)}'
        f'<line x1="{pad_l}" y1="{pad_t + ch}" x2="{width - pad_r}" y2="{pad_t + ch}" '
        f'stroke="#b0bec5" stroke-width="1.5"/>'
        f"{month_labels}"
        f'<g transform="translate({pad_l}, 5)">'
        f'<rect x="0" y="0" width="10" height="10" fill="#f39c12"/>'
        f'<text x="15" y="10" font-size="11" fill="#5a6b7d">Monthly Sessions</text>'
        f'<rect x="115" y="0" width="10" height="10" fill="#1E88E5"/>'
        f'<text x="130" y="10" font-size="11" fill="#5a6b7d">YTD Cumulative Sessions</text>'
        f'</g>'
        f'</svg>'
    )


# ---- KPI & list icons (inline SVG) ----

def kpi_icon_grades() -> str:
    return (
        '<svg width="28" height="28" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">'
        '<path fill="#5C6CE5" d="M12 3L1 9l4 2v8l7 4 7-4v-8l4-2L12 3zm0 2.2l6.5 3.5L12 12.3 5.5 8.7 12 5.2z"/>'
        '<path fill="#3F51B5" d="M11 11v8.3l-5-2.8v-6.5l5 2.8zm2 0l5-2.8v6.5l-5 2.8V11z"/>'
        "</svg>"
    )


def kpi_icon_activities() -> str:
    return (
        '<svg width="28" height="28" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">'
        '<path fill="#27AE60" d="M4 4h7v7H4V4zm9 0h7v7h-7V4zM4 13h7v7H4v-7zm9 3h3v4h4v-7h-7v3z"/>'
        "</svg>"
    )


def kpi_icon_sessions() -> str:
    return (
        '<svg width="28" height="28" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">'
        '<rect x="3" y="5" width="18" height="16" rx="2" fill="#FF9800"/>'
        '<rect x="3" y="5" width="18" height="5" fill="#F57C00"/>'
        '<rect x="7" y="2" width="2" height="4" rx="1" fill="#E65100"/>'
        '<rect x="15" y="2" width="2" height="4" rx="1" fill="#E65100"/>'
        '<rect x="7" y="13" width="3" height="3" fill="#fff"/>'
        '<rect x="11" y="13" width="3" height="3" fill="#fff"/>'
        "</svg>"
    )


def kpi_icon_noshow() -> str:
    return (
        '<svg width="28" height="28" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">'
        '<circle cx="12" cy="12" r="9" fill="#FFEBEE" stroke="#E53935" stroke-width="2"/>'
        '<path d="M9 9l6 6M15 9l-6 6" stroke="#E53935" stroke-width="2" stroke-linecap="round"/>'
        "</svg>"
    )


def kpi_icon_completion() -> str:
    return (
        '<svg width="28" height="28" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">'
        '<circle cx="12" cy="12" r="9" fill="none" stroke="#1E88E5" stroke-width="2"/>'
        '<circle cx="12" cy="12" r="5" fill="none" stroke="#90CAF9" stroke-width="2"/>'
        '<circle cx="12" cy="12" r="2" fill="#1565C0"/>'
        "</svg>"
    )


def icon_check() -> str:
    return (
        '<svg width="16" height="16" viewBox="0 0 16 16">'
        '<circle cx="8" cy="8" r="8" fill="#27AE60"/>'
        '<path d="M4.5 8.2l2.2 2.2 4.8-5" stroke="#fff" stroke-width="1.6" '
        'fill="none" stroke-linecap="round" stroke-linejoin="round"/>'
        "</svg>"
    )


def icon_observation(index: int) -> str:
    """Science flask, code, school, target — matching reference icons."""
    icons = [
        # Green beaker / science
        ('#e8f5e9',
         '<path fill="#27AE60" d="M6 3h4v4l3 7a2 2 0 01-2 2H5a2 2 0 01-2-2l3-7V3z"/>'
         '<rect fill="#A5D6A7" x="7" y="2" width="2" height="2"/>'),
        # Orange code brackets
        ('#fff3e0',
         '<text x="5" y="12" font-size="10" font-weight="800" fill="#F57C00">&lt;/&gt;</text>'),
        # Blue building / school
        ('#e3f2fd',
         '<rect fill="#1E88E5" x="3" y="7" width="10" height="7"/>'
         '<polygon fill="#1565C0" points="8,3 13,7 3,7"/>'
         '<rect fill="#fff" x="7" y="10" width="2" height="4"/>'),
        # Purple target
        ('#f3e5f5',
         '<circle fill="#9C27B0" cx="8" cy="8" r="6" fill-opacity="0.3"/>'
         '<circle fill="none" stroke="#9C27B0" stroke-width="1.5" cx="8" cy="8" r="4"/>'
         '<circle fill="#9C27B0" cx="8" cy="8" r="1.5"/>'),
    ]
    bg, path = icons[index % 4]
    return (
        f'<svg width="28" height="28" viewBox="0 0 16 16" xmlns="http://www.w3.org/2000/svg" '
        f'style="display:block;margin:0 auto;">'
        f'<circle cx="8" cy="8" r="8" fill="{bg}"/>{path}</svg>'
    )


def icon_section_chart() -> str:
    return (
        '<svg width="14" height="14" viewBox="0 0 16 16" style="vertical-align:middle;margin-right:4px;">'
        '<circle fill="#1E88E5" cx="8" cy="8" r="7" fill-opacity="0.15"/>'
        '<path fill="#1E88E5" d="M4 11V7h2v4H4zm3-3v3h2V8H7zm3-2v5h2V6h-2z"/>'
        "</svg>"
    )


def _png_data_uri(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def _hex_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def bar_chart_png(bar_chart: list[dict[str, Any]], width: int = 470, height: int = 205, max_value: int = None) -> str:
    """Raster bar chart — renders reliably in wkhtmltopdf PDF."""
    img = Image.new("RGB", (width, height), "#FFFFFF")
    draw = ImageDraw.Draw(img)
    if not bar_chart:
        return _png_data_uri(img)

    pad_l, pad_b, pad_t = 30, 35, 28  # increased pad_b for legend
    chart_w = width - pad_l - 12
    chart_h = height - pad_b - pad_t
    max_val = max_value if max_value else max(b["value"] for b in bar_chart) or 1
    n_grades = len(bar_chart) // 2
    bar_w = max(10, int((chart_w / n_grades) * 0.35))
    bar_gap = 0  # no gap between monthly and cumulative bar
    grade_gap = chart_w / n_grades

    for tick in range(5):
        gy = pad_t + chart_h - (tick / 4) * chart_h
        draw.line([(pad_l, gy), (width - 8, gy)], fill="#DDE5EF", width=1)
        val = int(max_val * tick / 4)
        draw.text((pad_l - 22, gy - 5), str(val), fill="#8899AA")

    draw.line(
        [(pad_l, pad_t + chart_h), (width - 8, pad_t + chart_h)],
        fill="#B0BEC5",
        width=2,
    )

    for i in range(0, len(bar_chart), 2):
        grade = bar_chart[i]["grade"]
        # Monthly
        b_monthly = bar_chart[i]
        x_monthly = pad_l + (i // 2) * grade_gap
        h_monthly = (b_monthly["value"] / max_val) * chart_h if max_val else 0
        y_monthly = pad_t + chart_h - h_monthly
        # Orange gradient effect - draw multiple horizontal strips
        num_strips = 20
        for strip in range(num_strips):
            strip_h = h_monthly / num_strips
            strip_y = y_monthly + strip * strip_h
            strip_intensity = strip / num_strips
            # Light orange at bottom, dark orange at top
            r = 255
            g = int(200 - (60 * strip_intensity))
            b = int(150 - (150 * strip_intensity))
            draw.rectangle([x_monthly, strip_y, x_monthly + bar_w, strip_y + strip_h + 1], fill=(r, g, b))
        tw_val = len(str(b_monthly["value"])) * 4
        draw.text((x_monthly + bar_w / 2 - tw_val, max(y_monthly - 14, pad_t)), str(b_monthly["value"]), fill="#0B2D52")

        # Cumulative
        b_cumulative = bar_chart[i + 1]
        x_cumulative = x_monthly + bar_w + bar_gap
        h_cumulative = (b_cumulative["value"] / max_val) * chart_h if max_val else 0
        y_cumulative = pad_t + chart_h - h_cumulative
        # Red gradient effect - draw multiple horizontal strips
        for strip in range(num_strips):
            strip_h = h_cumulative / num_strips
            strip_y = y_cumulative + strip * strip_h
            strip_intensity = strip / num_strips
            # Light red at bottom, dark red at top
            r = int(255 - (35 * strip_intensity))
            g = int(180 - (160 * strip_intensity))
            b = int(180 - (160 * strip_intensity))
            draw.rectangle([x_cumulative, strip_y, x_cumulative + bar_w, strip_y + strip_h + 1], fill=(r, g, b))
        tw_val_c = len(str(b_cumulative["value"])) * 4
        draw.text((x_cumulative + bar_w / 2 - tw_val_c, max(y_cumulative - 14, pad_t)), str(b_cumulative["value"]), fill="#0B2D52")

        # Grade label
        tw_grade = len(str(grade)) * 4
        draw.text((x_monthly + bar_w + bar_gap / 2 - tw_grade, height - 18), str(grade), fill="#5A6B7D")

    # Legend
    # Monthly (orange)
    draw.rectangle([pad_l, 8, pad_l + 10, 18], fill=_hex_rgb("#FF9800"))
    draw.text((pad_l + 15, 6), "Monthly", fill="#5A6B7D")
    # Cumulative (red)
    draw.rectangle([pad_l + 85, 8, pad_l + 95, 18], fill=_hex_rgb("#F44336"))
    draw.text((pad_l + 100, 6), "Cumulative", fill="#5A6B7D")

    return _png_data_uri(img)


def line_chart_png(monthly: dict[str, Any], width: int = 470, height: int = 200) -> str:
    """Raster line chart — renders reliably in wkhtmltopdf PDF."""
    img = Image.new("RGB", (width, height), "#FFFFFF")
    draw = ImageDraw.Draw(img)
    labels = monthly["labels"]
    sessions = monthly["sessions"]
    cumulative_sessions = monthly.get("cumulative_sessions", [])
    last_month_idx = monthly.get("last_month_idx", len(labels)-1)
    max_v = monthly.get("max_value") or (max(sessions or [0]) if sessions else 1)

    pad_l, pad_r, pad_t, pad_b = 32, 12, 36, 26
    cw = width - pad_l - pad_r
    ch = height - pad_t - pad_b
    n = len(labels) - 1 if len(labels) > 1 else 1

    def pts(values: list[int], up_to_idx: int = None) -> list[tuple[float, float]]:
        out = []
        end_idx = up_to_idx if up_to_idx is not None else len(values)-1
        for i, v in enumerate(values):
            if i > end_idx:
                break
            x = pad_l + (i / n) * cw
            y = pad_t + ch - (v / max_v) * ch
            out.append((x, y))
        return out

    for tick in range(5):
        gy = pad_t + ch - (tick / 4) * ch
        draw.line([(pad_l, gy), (width - pad_r, gy)], fill="#EEF2F7", width=1)
        draw.text((pad_l - 26, gy - 5), str(int(max_v * tick / 4)), fill="#8899AA")

    draw.line([(pad_l, pad_t + ch), (width - pad_r, pad_t + ch)], fill="#B0BEC5", width=2)

    sess = pts(sessions)
    cum = pts(cumulative_sessions, up_to_idx=last_month_idx)

    def draw_series(points: list[tuple[float, float]], color: str, width_line: int = 2) -> None:
        if len(points) >= 2:
            draw.line(points, fill=_hex_rgb(color), width=width_line)
        for x, y in points:
            draw.ellipse([x - 3, y - 3, x + 3, y + 3], fill=_hex_rgb(color), outline="#FFFFFF")

    draw_series(sess, "#F39C12", 3)
    draw_series(cum, "#1E88E5", 3)

    # Add number labels above points (only for sessions, to avoid clutter)
    for i, (x, y) in enumerate(sess):
        val = sessions[i]
        text = str(val)
        # Calculate text width for centering
        bbox = draw.textbbox((0, 0), text)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        draw.text((x - tw / 2, y - th - 10), text, fill="#F39C12")

    for i, lbl in enumerate(labels):
        x = pad_l + (i / n) * cw
        draw.text((x - 8, height - 14), lbl, fill="#5A6B7D")

    return _png_data_uri(img)


def stacked_bar_chart_svg(
    grade_module_data: list[dict[str, Any]], 
    module_color_assignment: dict[str, str],
    width: int = 470, 
    height: int = 205,
    title: str = "Module Distribution"
) -> str:
    if not grade_module_data:
        return f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}"></svg>'
    
    # Calculate maximum total activities per grade for scaling
    max_total = max(
        sum(m["count"] for m in grade_data["modules"]) 
        for grade_data in grade_module_data
    ) or 1
    # Don't round - use actual max for accurate bar heights
    if max_total < 5:
        max_total = 5  # Minimum scale for small values
    
    pad_l, pad_b, pad_t = 28, 26, 22  # Tighter padding
    chart_w = width - pad_l - 6
    chart_h = height - pad_b - pad_t
    n_grades = len(grade_module_data)
    bar_w = max(12, (chart_w / n_grades) * 0.6)  # Narrow bars for 10 grades
    grade_gap = chart_w / n_grades  # Gap between start of each grade's bar
    
    bars = []
    for i, grade_data in enumerate(grade_module_data):
        grade = grade_data["grade"]
        modules = grade_data["modules"]
        total = sum(m["count"] for m in modules)
        x = pad_l + i * grade_gap + (grade_gap - bar_w) / 2
        current_y = pad_t + chart_h
        
        for module in modules:
            count = module["count"]
            if count <= 0:
                continue
            color = module["color"]
            h = (count / max_total) * chart_h
            y = current_y - h
            
            bars.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{max(h, 2):.1f}" '
                f'fill="{color}" stroke="#ffffff" stroke-width="0.4"/>'
            )
            # Add count label if height is sufficient
            if h > 9:
                bars.append(
                    f'<text x="{x + bar_w/2:.1f}" y="{y + h/2 + 2.2:.1f}" text-anchor="middle" '
                    f'font-size="7" font-weight="700" fill="#ffffff">{count}</text>'
                )
            current_y = y
        
        # Grade label below the bar
        bars.append(
            f'<text x="{x + bar_w/2:.1f}" y="{height - 6}" text-anchor="middle" '
            f'font-size="9" font-weight="600" fill="#5a6b7d">{_esc(grade)}</text>'
        )
    
    grid = []
    for tick in range(0, 5):
        gy = pad_t + chart_h - (tick / 4) * chart_h
        val = int(round(max_total * tick / 4))
        grid.append(
            f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{width - 6}" y2="{gy:.1f}" '
            f'stroke="#eef2f7" stroke-width="1"/>'
            f'<text x="{pad_l - 3}" y="{gy + 3:.1f}" text-anchor="end" '
            f'font-size="9" fill="#8899aa">{val}</text>'
        )
    
    # Legend (horizontal layout to save vertical space)
    legend = []
    legend_x = pad_l
    legend_y = 4
    modules_sorted = sorted(module_color_assignment.keys())
    legend_item_width = 140
    for i, module in enumerate(modules_sorted):
        color = module_color_assignment[module]
        x = legend_x + i * legend_item_width
        y = legend_y
        legend.append(
            f'<rect x="{x}" y="{y}" width="7" height="7" fill="{color}" rx="2"/>'
            f'<text x="{x + 11}" y="{y + 5.5}" font-size="10" fill="#5a6b7d">{_esc(module)}</text>'
        )
    
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" style="display:block;">'
        f'<text x="7" y="{(pad_t + chart_h)/2:.0f}" font-size="10" fill="#5a6b7d" '
        f'transform="rotate(-90 7 {(pad_t + chart_h)/2:.0f})" text-anchor="middle">No. of Activities</text>'
        f'{"".join(grid)}'
        f'<line x1="{pad_l}" y1="{pad_t + chart_h}" x2="{width - 6}" '
        f'y2="{pad_t + chart_h}" stroke="#b0bec5" stroke-width="1.4"/>'
        f'{"".join(bars)}'
        f'{"".join(legend)}'
        f'</svg>'
    )


def stacked_bar_chart_png(
    grade_module_data: list[dict[str, Any]], 
    module_color_assignment: dict[str, str],
    width: int = 470, 
    height: int = 205,
    title: str = "Module Distribution"
) -> str:
    img = Image.new("RGB", (width, height), "#FFFFFF")
    draw = ImageDraw.Draw(img)
    if not grade_module_data:
        return _png_data_uri(img)
    
    # Calculate maximum total activities per grade for scaling
    max_total = max(
        sum(m["count"] for m in grade_data["modules"]) 
        for grade_data in grade_module_data
    ) or 1
    # Don't round - use actual max for accurate bar heights
    if max_total < 5:
        max_total = 5  # Minimum scale for small values
    
    pad_l, pad_b, pad_t = 28, 26, 22  # Tighter padding
    chart_w = width - pad_l - 6
    chart_h = height - pad_b - pad_t
    n_grades = len(grade_module_data)
    bar_w = max(12, int((chart_w / n_grades) * 0.6))  # Narrow bars for 10 grades
    grade_gap = chart_w / n_grades  # Gap between start of each grade's bar
    
    # Grid
    for tick in range(5):
        gy = pad_t + chart_h - (tick / 4) * chart_h
        draw.line([(pad_l, gy), (width - 6, gy)], fill="#DDE5EF", width=1)
        val = int(max_total * tick / 4)
        draw.text((pad_l - 22, gy - 5), str(val), fill="#8899AA")
    
    # Baseline
    draw.line(
        [(pad_l, pad_t + chart_h), (width - 6, pad_t + chart_h)],
        fill="#B0BEC5",
        width=2,
    )
    
    # Draw bars
    for i, grade_data in enumerate(grade_module_data):
        grade = grade_data["grade"]
        modules = grade_data["modules"]
        total = sum(m["count"] for m in modules)
        x = pad_l + i * grade_gap + (grade_gap - bar_w) / 2
        current_y = pad_t + chart_h
        
        for module in modules:
            count = module["count"]
            if count <= 0:
                continue
            color = module["color"]
            h = (count / max_total) * chart_h
            y = current_y - h
            
            # Use integer coordinates for rect to avoid issues
            x1 = int(round(x))
            y1 = int(round(y))
            x2 = int(round(x + bar_w))
            y2 = int(round(current_y))
            draw.rectangle([x1, y1, x2, y2], fill=_hex_rgb(color), outline="#FFFFFF")
            # Add count label if height is sufficient
            if h > 9:
                text = str(count)
                bbox = draw.textbbox((0, 0), text)
                tw = bbox[2] - bbox[0]
                th = bbox[3] - bbox[1]
                draw.text((x + bar_w / 2 - tw / 2, y + h / 2 - th / 2), text, fill="#FFFFFF")
            current_y = y
        
        # Grade label below the bar
        tw_grade = draw.textbbox((0, 0), grade)[2] - draw.textbbox((0, 0), grade)[0]
        draw.text((x + bar_w / 2 - tw_grade / 2, height - 15), grade, fill="#5A6B7D")
    
    # Legend (horizontal layout to save vertical space)
    legend_x = pad_l
    legend_y = 4
    modules_sorted = sorted(module_color_assignment.keys())
    legend_item_width = 140
    
    for i, module in enumerate(modules_sorted):
        color = module_color_assignment[module]
        x = int(round(legend_x + i * legend_item_width))
        y = int(round(legend_y))
        draw.rectangle([x, y, x + 7, y + 7], fill=_hex_rgb(color))
        draw.text((x + 11, y + 4), module, fill="#5A6B7D")
    
    return _png_data_uri(img)


def icon_camera_outline(size: int = 30) -> str:
    """Outline camera icon (white on transparent) for the Activity Showcase banner."""
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" '
        f'xmlns="http://www.w3.org/2000/svg" style="display:block;margin:0 auto;">'
        '<rect x="2.5" y="6.5" width="19" height="14" rx="2.5" fill="none" '
        'stroke="#5ee6d8" stroke-width="1.6"/>'
        '<path d="M8 6.5l1.5-2.3h5l1.5 2.3" fill="none" stroke="#5ee6d8" stroke-width="1.6" '
        'stroke-linejoin="round"/>'
        '<circle cx="12" cy="13.3" r="4.1" fill="none" stroke="#5ee6d8" stroke-width="1.6"/>'
        '<circle cx="12" cy="13.3" r="1.5" fill="#5ee6d8"/>'
        '<circle cx="18.2" cy="9.3" r="0.9" fill="#5ee6d8"/>'
        "</svg>"
    )


def icon_gallery_outline(size: int = 30) -> str:
    """Outline stacked-photos icon (white on transparent) for the Activity Showcase banner."""
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" '
        f'xmlns="http://www.w3.org/2000/svg" style="display:block;margin:0 auto;">'
        '<rect x="5.5" y="2.5" width="14" height="14" rx="1.8" transform="rotate(8 12.5 9.5)" '
        'fill="none" stroke="#5ee6d8" stroke-width="1.3" opacity="0.55"/>'
        '<rect x="2.5" y="5.5" width="16" height="14" rx="1.8" fill="none" '
        'stroke="#5ee6d8" stroke-width="1.6"/>'
        '<circle cx="7" cy="10" r="1.6" fill="none" stroke="#5ee6d8" stroke-width="1.4"/>'
        '<path d="M3.2 17.5l4.3-4.4a1.4 1.4 0 012 0l2.3 2.3 2.4-2.5a1.4 1.4 0 012 0l2.6 2.7" '
        'fill="none" stroke="#5ee6d8" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"/>'
        "</svg>"
    )


def icon_globe() -> str:
    return (
        '<svg width="16" height="16" viewBox="0 0 16 16" '
        'style="vertical-align:middle;display:inline-block;margin-right:8px;">'
        '<circle cx="8" cy="8" r="7" fill="none" stroke="#FFFFFF" stroke-width="1.4"/>'
        '<ellipse cx="8" cy="8" rx="3" ry="7" fill="none" stroke="#FFFFFF" stroke-width="1"/>'
        '<line x1="1" y1="8" x2="15" y2="8" stroke="#FFFFFF" stroke-width="1"/>'
        "</svg>"
    )


def build_all_charts(metrics: dict[str, Any], report_month: str = "") -> dict[str, str]:
    sub_module_segments = metrics["sub_module_segments"]
    module_segments = metrics["module_segments"]
    total = metrics["kpis"]["total_activities"]
    center = f"{total}\nActivities" if total else ""
    
    # Chart title with month name
    chart_title = "Module Distribution"
    if report_month:
        chart_title = f"Module Distribution - {report_month}"

    return {
        "donut_top_svg": donut_svg(sub_module_segments, size=110),
        "donut_bottom_svg": donut_svg(sub_module_segments, size=200, center_html=center),
        "pie_module_svg": pie_svg(module_segments, size=150),
        "module_stacked_bar_svg": stacked_bar_chart_svg(
            metrics.get("grade_module_data", []),
            metrics.get("module_color_assignment", {}),
            width=780,
            height=240,
            title=chart_title
        ),
        "module_stacked_bar_png": stacked_bar_chart_png(
            metrics.get("grade_module_data", []),
            metrics.get("module_color_assignment", {}),
            width=780,
            height=240,
            title=chart_title
        ),
        "bar_chart_svg": bar_chart_svg(metrics["bar_chart"], width=495, height=240, max_value=metrics.get("bar_chart_max_value")),
        "line_chart_svg": line_chart_svg(metrics["monthly"], width=495, height=235),
        "header_curve_svg": (
            '<svg width="680" height="205" xmlns="http://www.w3.org/2000/svg" '
            'style="display:block;position:absolute;left:0;top:0;z-index:0;">'
            '<path fill="#0b2d52" d="M0,0 L680,0 L680,145 Q520,205 360,205 L0,205 Z"/>'
            '<g opacity="0.07" fill="#fff">'
            '<circle cx="80" cy="50" r="12"/><circle cx="200" cy="90" r="8"/>'
            '<circle cx="320" cy="40" r="10"/><rect x="140" y="120" width="20" height="20" rx="3"/>'
            '</g></svg>'
        ),
        "kpi_grades_icon": kpi_icon_grades(),
        "kpi_activities_icon": kpi_icon_activities(),
        "kpi_sessions_icon": kpi_icon_sessions(),
        "kpi_noshow_icon": kpi_icon_noshow(),
        "kpi_completion_icon": kpi_icon_completion(),
        "icon_check": icon_check(),
        "icon_globe": icon_globe(),
        "icon_section_chart": icon_section_chart(),
    }
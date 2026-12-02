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
    """Donut chart as inline SVG (Chromium/wkhtmltopdf-safe)."""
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
    """Three overlapping hexagonal student photos."""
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


def bar_chart_svg(bar_chart: list[dict[str, Any]], width: int = 470, height: int = 205, max_value: int = None) -> str:
    if not bar_chart:
        return f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}"></svg>'

    max_val = max_value if max_value else max(b["value"] for b in bar_chart) or 1
    n_grades = max(1, len(bar_chart) // 3)
    # Extra left padding if Y-axis has 3- or 4-digit numbers
    pad_l = 38 if max_val >= 100 else 30
    pad_b, pad_t = 35, 32
    chart_w = width - pad_l - 12
    chart_h = height - pad_b - pad_t
    grade_gap = chart_w / n_grades
    bar_w = max(7.0, min(22.0, grade_gap * 0.25))
    bar_gap = 1.0

    # Auto-scale value label font size when many grades or 3-digit numbers exist
    val_fs = 8.0 if (n_grades >= 8 or max_val >= 100) else 9.5

    grad_defs = []
    for i in range(len(bar_chart)):
        bar_type = i % 3
        if bar_type == 0:
            light_r, light_g, light_b = 255, 200, 150
            dark_r, dark_g, dark_b = 255, 140, 0
        elif bar_type == 1:
            light_r, light_g, light_b = 255, 180, 180
            dark_r, dark_g, dark_b = 220, 20, 20
        else:
            light_r, light_g, light_b = 180, 202, 230
            dark_r, dark_g, dark_b = 86, 130, 180

        gid = f"barGrad{i}"
        grad_defs.append(
            f'<linearGradient id="{gid}" x1="0" y1="1" x2="0" y2="0">'
            f'<stop offset="0%" stop-color="rgb({light_r},{light_g},{light_b})"/>'
            f'<stop offset="100%" stop-color="rgb({dark_r},{dark_g},{dark_b})"/>'
            f'</linearGradient>'
        )

    halo_style = 'paint-order:stroke;stroke:#ffffff;stroke-width:2.5px;stroke-linejoin:round;'
    bars = []
    for i in range(0, len(bar_chart), 3):
        grade = bar_chart[i]["grade"]
        cluster_w = (bar_w * 3) + (bar_gap * 2)
        x_monthly = pad_l + (i // 3) * grade_gap + max(2.0, (grade_gap - cluster_w) / 2)

        b_monthly = bar_chart[i]
        h_monthly = (b_monthly["value"] / max_val) * chart_h if max_val else 0
        y_monthly = pad_t + chart_h - h_monthly

        b_cumulative = bar_chart[i + 1]
        x_cumulative = x_monthly + bar_w + bar_gap
        h_cumulative = (b_cumulative["value"] / max_val) * chart_h if max_val else 0
        y_cumulative = pad_t + chart_h - h_cumulative

        b_planned = bar_chart[i + 2]
        x_planned = x_cumulative + bar_w + bar_gap
        h_planned = (b_planned["value"] / max_val) * chart_h if max_val else 0
        y_planned = pad_t + chart_h - h_planned

        bars.append(
            f'<rect x="{x_monthly:.1f}" y="{y_monthly:.1f}" width="{bar_w:.1f}" height="{max(h_monthly, 3):.1f}" '
            f'fill="url(#barGrad{i})" rx="3" stroke="#ffffff" stroke-width="0.5"/>'
            f'<text x="{x_monthly + bar_w/2:.1f}" y="{max(y_monthly - 3, pad_t - 2):.1f}" text-anchor="middle" '
            f'font-size="{val_fs}" font-weight="700" fill="#0b2d52" style="{halo_style}">{b_monthly["value"]}</text>'
            f'<rect x="{x_cumulative:.1f}" y="{y_cumulative:.1f}" width="{bar_w:.1f}" height="{max(h_cumulative, 3):.1f}" '
            f'fill="url(#barGrad{i + 1})" rx="3" stroke="#ffffff" stroke-width="0.5"/>'
            f'<text x="{x_cumulative + bar_w/2:.1f}" y="{max(y_cumulative - 3, pad_t - 2):.1f}" text-anchor="middle" '
            f'font-size="{val_fs}" font-weight="700" fill="#0b2d52" style="{halo_style}">{b_cumulative["value"]}</text>'
            f'<rect x="{x_planned:.1f}" y="{y_planned:.1f}" width="{bar_w:.1f}" height="{max(h_planned, 3):.1f}" '
            f'fill="url(#barGrad{i + 2})" rx="3" stroke="#ffffff" stroke-width="0.5"/>'
            f'<text x="{x_planned + bar_w/2:.1f}" y="{max(y_planned - 3, pad_t - 2):.1f}" text-anchor="middle" '
            f'font-size="{val_fs}" font-weight="700" fill="#0b2d52" style="{halo_style}">{b_planned["value"]}</text>'
            f'<text x="{x_monthly + cluster_w / 2:.1f}" y="{height - 12}" text-anchor="middle" '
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

    legend = []
    legend_y = 8
    bar_legend_items = [
        ("#FF9800", "Monthly"),
        ("#DC1414", "Cumulative"),
        ("#4E73A8", "Planned (Year)"),
    ]
    cursor_x = float(pad_l)
    for color, lbl in bar_legend_items:
        legend.append(
            f'<rect x="{cursor_x:.1f}" y="{legend_y}" width="10" height="10" fill="{color}" rx="2"/>'
            f'<text x="{cursor_x + 15:.1f}" y="{legend_y + 8}" font-size="11" fill="#5a6b7d">{lbl}</text>'
        )
        cursor_x += 15.0 + (len(lbl) * 6.0) + 22.0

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
    """Collision-proof dual-series line chart (Monthly vs YTD Cumulative Sessions)."""
    labels = monthly["labels"]
    sessions = monthly["sessions"]
    cumulative_sessions = monthly.get("cumulative_sessions", [])
    last_month_idx = monthly.get("last_month_idx", len(labels) - 1)
    max_v = monthly.get("max_value") or (max(sessions or [0]) if sessions else 1)

    # Extra left padding for 3- or 4-digit numbers and extra top headroom so top labels never clip legend
    pad_l = 38 if max_v >= 100 else 32
    pad_r, pad_t, pad_b = 16, 40, 26
    cw = width - pad_l - pad_r
    ch = height - pad_t - pad_b
    n = len(labels) - 1 if len(labels) > 1 else 1
    base_y = pad_t + ch

    # Slightly tighter font when 4-digit numbers (1000+) appear across many months
    lbl_fs = "8" if max_v >= 1000 else "9"
    halo = 'paint-order:stroke;stroke:#ffffff;stroke-width:3px;stroke-linejoin:round;'

    def get_xy(idx: int, val: int) -> tuple[float, float]:
        x = pad_l + (idx / n) * cw
        y = pad_t + ch - (val / max_v) * ch
        return x, y

    def series_points(values: list[int], up_to_idx: int) -> str:
        pts = []
        for i, v in enumerate(values):
            if i > up_to_idx:
                break
            x, y = get_xy(i, v)
            pts.append(f"{x:.1f},{y:.1f}")
        return " ".join(pts)

    def markers(values: list[int], color: str, up_to_idx: int) -> str:
        m = []
        for i, v in enumerate(values):
            if i > up_to_idx:
                break
            x, y = get_xy(i, v)
            m.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.2" fill="{color}" '
                f'stroke="#fff" stroke-width="1.2"/>'
            )
        return "".join(m)

    # Smart collision-free label placement for both series
    smart_labels: list[str] = []
    for i in range(min(len(labels), last_month_idx + 1)):
        m_val = sessions[i] if i < len(sessions) else 0
        c_val = cumulative_sessions[i] if i < len(cumulative_sessions) else 0
        x, y_m = get_xy(i, m_val)
        _, y_c = get_xy(i, c_val)

        if m_val == c_val:
            # First active month where Monthly == YTD: draw ONE clean label above the shared point
            ly = max(pad_t - 10, y_c - 9)
            smart_labels.append(
                f'<text x="{x:.1f}" y="{ly:.1f}" text-anchor="middle" '
                f'font-size="{lbl_fs}" font-weight="700" fill="#1E88E5" style="{halo}">{c_val}</text>'
            )
        else:
            # YTD Cumulative (Blue): always sits ABOVE the blue line
            ly_c = max(pad_t - 10, y_c - 8)
            smart_labels.append(
                f'<text x="{x:.1f}" y="{ly_c:.1f}" text-anchor="middle" '
                f'font-size="{lbl_fs}" font-weight="700" fill="#1E88E5" style="{halo}">{c_val}</text>'
            )

            # Monthly Sessions (Orange): place BELOW the orange dot if blue line is close above it (< 28px),
            # otherwise place slightly above the orange dot (clamped safely away from blue & baseline)
            vertical_gap = abs(y_m - y_c)
            if vertical_gap < 28 and (base_y - y_m) >= 14:
                ly_m = min(base_y - 3, y_m + 13)
            elif (y_m - ly_c) < 13:
                ly_m = min(base_y - 3, y_m + 13)
            else:
                ly_m = y_m - 7

            smart_labels.append(
                f'<text x="{x:.1f}" y="{ly_m:.1f}" text-anchor="middle" '
                f'font-size="{lbl_fs}" font-weight="700" fill="#e67e00" style="{halo}">{m_val}</text>'
            )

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
            f'<text x="{pad_l - 4}" y="{gy + 3:.1f}" text-anchor="end" '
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
        f'<polyline fill="none" stroke="#1E88E5" stroke-width="2.5" points="{cum_pts}"/>'
        f'{markers(sessions, "#f39c12", up_to_idx=last_month_idx)}'
        f'{markers(cumulative_sessions, "#1E88E5", up_to_idx=last_month_idx)}'
        f'{"".join(smart_labels)}'
        f'<line x1="{pad_l}" y1="{base_y}" x2="{width - pad_r}" y2="{base_y}" '
        f'stroke="#b0bec5" stroke-width="1.5"/>'
        f"{month_labels}"
        f'<g transform="translate({pad_l}, 4)">'
        f'<rect x="0" y="0" width="10" height="10" fill="#f39c12" rx="2"/>'
        f'<text x="15" y="9" font-size="11" fill="#5a6b7d">Monthly Sessions</text>'
        f'<rect x="130" y="0" width="10" height="10" fill="#1E88E5" rx="2"/>'
        f'<text x="145" y="9" font-size="11" fill="#5a6b7d">YTD Cumulative Sessions</text>'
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
    icons = [
        ('#e8f5e9',
         '<path fill="#27AE60" d="M6 3h4v4l3 7a2 2 0 01-2 2H5a2 2 0 01-2-2l3-7V3z"/>'
         '<rect fill="#A5D6A7" x="7" y="2" width="2" height="2"/>'),
        ('#fff3e0',
         '<text x="5" y="12" font-size="10" font-weight="800" fill="#F57C00">&lt;/&gt;</text>'),
        ('#e3f2fd',
         '<rect fill="#1E88E5" x="3" y="7" width="10" height="7"/>'
         '<polygon fill="#1565C0" points="8,3 13,7 3,7"/>'
         '<rect fill="#fff" x="7" y="10" width="2" height="4"/>'),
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


def stacked_bar_chart_svg(
    grade_module_data: list[dict[str, Any]],
    module_color_assignment: dict[str, str],
    width: int = 470,
    height: int = 205,
    title: str = "Module Distribution"
) -> str:
    if not grade_module_data:
        return f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}"></svg>'

    max_total = max(
        sum(m["count"] for m in grade_data["modules"])
        for grade_data in grade_module_data
    ) or 1
    if max_total < 5:
        max_total = 5

    pad_l = 34 if max_total >= 100 else 28
    pad_b, pad_t = 26, 24
    chart_w = width - pad_l - 6
    chart_h = height - pad_b - pad_t
    n_grades = len(grade_module_data)
    bar_w = max(12.0, min(52.0, (chart_w / n_grades) * 0.58))
    grade_gap = chart_w / n_grades

    bars = []
    for i, grade_data in enumerate(grade_module_data):
        grade = grade_data["grade"]
        modules = grade_data["modules"]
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
                f'fill="{color}" stroke="#ffffff" stroke-width="0.6"/>'
            )
            if h >= 11:
                seg_fs = 7.5 if count >= 100 else 8.5
                bars.append(
                    f'<text x="{x + bar_w/2:.1f}" y="{y + h/2 + 2.8:.1f}" text-anchor="middle" '
                    f'font-size="{seg_fs}" font-weight="700" fill="#ffffff">{count}</text>'
                )
            current_y = y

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

    # Uniform legend spacing across all modules
    legend = []
    cursor_x = float(pad_l)
    legend_y = 4
    icon_text_gap = 12.0
    uniform_item_gap = 26.0
    modules_sorted = sorted(module_color_assignment.keys())

    for module in modules_sorted:
        color = module_color_assignment[module]
        legend.append(
            f'<rect x="{cursor_x:.1f}" y="{legend_y}" width="8" height="8" fill="{color}" rx="2"/>'
            f'<text x="{cursor_x + icon_text_gap:.1f}" y="{legend_y + 7}" font-size="10.5" fill="#5a6b7d">{_esc(module)}</text>'
        )
        approx_text_w = len(module) * 5.8
        cursor_x += icon_text_gap + approx_text_w + uniform_item_gap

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


def icon_camera_outline(size: int = 30) -> str:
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
            title=chart_title,
        ),
        "bar_chart_svg": bar_chart_svg(
            metrics["bar_chart"],
            width=495,
            height=240,
            max_value=metrics.get("bar_chart_max_value"),
        ),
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

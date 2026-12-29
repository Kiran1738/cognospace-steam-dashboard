import base64
import datetime
import io
import json
import re
import shutil
import subprocess
import tempfile
import time
import uuid
from collections import Counter
from pathlib import Path
from typing import Any

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from jinja2 import Environment, FileSystemLoader, select_autoescape
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
from PIL import Image
from pypdf import PdfWriter

from chart_builder import build_all_charts, icon_camera_outline, icon_gallery_outline, icon_observation
from data_analyzer import (
    DONE_PATTERN,
    ROMAN_GRADES,
    SteamDataAnalyzer,
    find_feedback_sheet_name,
    normalize_grade_label,
    parse_date_range,
    parse_flexible_date,
)
from db_sync import (
    is_sync_configured,
    load_master_curriculum,
    load_master_sessions,
    sync_school_workbook,
)
from generate_report import calculate_optimal_grid
from image_utils import build_activity_gallery, path_to_data_uri

try:
    from hero_animation import render_animated_login_hero
except ImportError:
    render_animated_login_hero = None

ROOT = Path(__file__).resolve().parent
DRAFT_ROOT = ROOT / ".draft_uploads"


def _load_cognospace_favicon() -> Image.Image | str:
    """
    Loads a dedicated square favicon (logos/favicon.png) if present, or automatically
    crops the square orange CognoSpace emblem from the left side of logos/company_logo.png
    so it renders large and crisp in the browser tab.
    """
    for custom_icon in (
        ROOT / "logos" / "favicon.png",
        ROOT / "logos" / "cognospace_icon.png",
        ROOT / "assets" / "favicon.png",
    ):
        if custom_icon.exists():
            try:
                return Image.open(custom_icon)
            except Exception:
                pass

    for logo_path in (
        ROOT / "logos" / "company_logo.png",
        ROOT / "logos" / "company_logo_light.png",
    ):
        if logo_path.exists():
            try:
                img = Image.open(logo_path).convert("RGBA")
                w, h = img.size
                emblem_box = img.crop((0, 0, min(w, int(h * 1.08)), h))
                bbox = emblem_box.getbbox()
                if bbox:
                    emblem_box = emblem_box.crop(bbox)
                ew, eh = emblem_box.size
                side = max(ew, eh)
                square_icon = Image.new("RGBA", (side, side), (0, 0, 0, 0))
                square_icon.paste(emblem_box, ((side - ew) // 2, (side - eh) // 2))
                return square_icon.resize((64, 64), Image.Resampling.LANCZOS)
            except Exception:
                pass

    return "🚀"


st.set_page_config(
    page_title="CognoSpace | STEAM Delivery Studio",
    page_icon=_load_cognospace_favicon(),
    layout="wide",
)


@st.cache_data(show_spinner=False)
def _get_ui_logo_data_uri() -> str:
    """
    Returns a light-background-friendly CognoSpace logo data URI for the web UI:
      1. Uses logos/company_logo_light.png (dark 'Space' wordmark) if present.
      2. Otherwise, auto-converts ONLY the white wordmark pixels ('Space' + underline
         + 'Experiential Learning') of logos/company_logo.png to dark charcoal (#3c3c3b),
         preserving the white gears inside the left emblem and leaving the file untouched
         for the dark-navy A3 PDF report header.
    """
    for light_bg_candidate in (
        ROOT / "logos" / "company_logo_light.png",
        ROOT / "logos" / "company_logo_dark_text.png",
        ROOT / "logos" / "cognospace_light.png",
    ):
        if light_bg_candidate.exists():
            return path_to_data_uri(light_bg_candidate)

    fallback_logo = ROOT / "logos" / "company_logo.png"
    if not fallback_logo.exists():
        return ""

    img = Image.open(fallback_logo).convert("RGBA")
    arr = np.array(img).copy()
    h, w = arr.shape[:2]

    # Find the transparent vertical gap separating the left C-head emblem from the wordmark
    col_max_a = arr[:, :, 3].max(axis=0)
    non_empty = np.where(col_max_a > 10)[0]
    left_edge = int(non_empty[0]) if len(non_empty) else 0
    search_lo = min(w - 1, left_edge + int(0.65 * h))
    search_hi = min(w, left_edge + int(1.35 * h))
    split_x = (
        search_lo + int(np.argmin(col_max_a[search_lo:search_hi]))
        if search_hi > search_lo
        else min(w, h)
    )

    # Recolor white/light-neutral pixels on the wordmark side to dark charcoal (#3c3c3b)
    rw = arr[:, split_x:, :]
    r_ch = rw[:, :, 0].astype(np.int16)
    b_ch = rw[:, :, 2].astype(np.int16)
    a_ch = rw[:, :, 3]
    white_wordmark_mask = (a_ch > 0) & (b_ch > 150) & ((r_ch - b_ch) < 55)
    rw[white_wordmark_mask, 0] = 60
    rw[white_wordmark_mask, 1] = 60
    rw[white_wordmark_mask, 2] = 59

    buf = io.BytesIO()
    Image.fromarray(arr, mode="RGBA").save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


@st.cache_data(show_spinner=False)
def _build_login_hero_visual() -> str:
    """
    Fallback static SVG orbital hero visual if hero_animation.py is unavailable.
    """
    for candidate in (
        ROOT / "assets" / "login_hero.png",
        ROOT / "assets" / "login_hero.jpg",
        ROOT / "assets" / "login_hero.jpeg",
        ROOT / "assets" / "login_hero.webp",
    ):
        if candidate.exists():
            uri = path_to_data_uri(candidate)
            return f'<img src="{uri}" alt="CognoSpace STEAM Studio" style="width:100%; height:auto; border-radius:20px; display:block;" />'

    svg_markup = """<svg viewBox="0 0 600 360" width="600" height="360" xmlns="http://www.w3.org/2000/svg">
      <circle cx="310" cy="184" r="134" fill="#fde7ce" stroke="#f5cfa6" stroke-width="1.5"/>
      <rect x="185" y="96" width="250" height="168" rx="16" fill="#ffffff" stroke="#f1e4d6" stroke-width="1.5"/>
    </svg>"""
    b64_svg = base64.b64encode(svg_markup.encode("utf-8")).decode("ascii")
    return f'<img src="data:image/svg+xml;base64,{b64_svg}" alt="CognoSpace STEAM Studio" style="width:100%; height:auto; display:block;" />'


def render_animated_studio_hero(
    school_name: str = "",
    active_stage: int = -1,
    status_text: str = "",
    height: int = 196,
) -> None:
    """
    Renders an interactive, 60fps JavaScript-animated CognoQuest-style Studio Hero Banner
    for the logged-in workspace with flowing SVG data-stream connectors, floating pipeline
    cards, cursor parallax, and live session state awareness.
    """
    cfg_json = json.dumps({
        "school": school_name,
        "activeStage": active_stage,
        "statusText": status_text,
    })
    hero_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<style>
  @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@500;600;700;800&display=swap');
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 100%;
    height: 100%;
    background: transparent !important;
    overflow: hidden;
    font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
    user-select: none;
  }}
  .hero-shell {{
    position: relative;
    margin: 6px 2px 10px 2px;
    padding: 20px 26px;
    border-radius: 24px;
    background: rgba(255, 255, 255, 0.92);
    border: 1.5px solid #f1e4d6;
    box-shadow: 0 12px 32px rgba(23, 24, 33, 0.05), 0 2px 8px rgba(234, 88, 12, 0.04);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 22px;
    overflow: hidden;
  }}
  .hero-aura {{
    position: absolute;
    right: -40px;
    top: -60px;
    width: 340px;
    height: 280px;
    background: radial-gradient(circle, rgba(251, 146, 60, 0.16) 0%, rgba(251, 146, 60, 0) 70%);
    pointer-events: none;
    z-index: 0;
  }}
  .hero-left {{
    position: relative;
    z-index: 2;
    display: flex;
    flex-direction: column;
    gap: 7px;
    max-width: 650px;
    flex: 1 1 380px;
  }}
  .eyebrow-row {{
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }}
  .eyebrow-pill {{
    display: inline-flex;
    align-items: center;
    gap: 7px;
    background: #fff9f2;
    border: 1px solid #fed7aa;
    color: #d95d16;
    padding: 4px 13px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 0.08em;
    text-transform: uppercase;
  }}
  .pulse-dot {{
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: #ea580c;
    box-shadow: 0 0 0 0 rgba(234, 88, 12, 0.55);
    animation: beaconPulse 1.8s infinite;
  }}
  @keyframes beaconPulse {{
    0% {{ box-shadow: 0 0 0 0 rgba(234, 88, 12, 0.55); }}
    70% {{ box-shadow: 0 0 0 7px rgba(234, 88, 12, 0); }}
    100% {{ box-shadow: 0 0 0 0 rgba(234, 88, 12, 0); }}
  }}
  .school-chip {{
    display: none;
    align-items: center;
    gap: 5px;
    background: #171821;
    color: #ffffff;
    padding: 4px 11px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 700;
  }}
  .hero-title {{
    font-size: clamp(22px, 2.2vw, 31px);
    font-weight: 800;
    line-height: 1.15;
    color: #171821;
    letter-spacing: -0.03em;
  }}
  .hl-orange {{
    color: #e86a17;
    position: relative;
    display: inline-block;
  }}
  .hl-orange::after {{
    content: "";
    position: absolute;
    left: 0;
    bottom: -2px;
    height: 4px;
    width: 100%;
    background: linear-gradient(90deg, #f97316, #ea580c);
    border-radius: 99px;
    transform-origin: left center;
    animation: drawUnderline 0.85s cubic-bezier(0.22, 1, 0.36, 1) forwards;
  }}
  @keyframes drawUnderline {{
    from {{ transform: scaleX(0); }}
    to {{ transform: scaleX(1); }}
  }}
  .hl-indigo {{ color: #4c4975; }}
  .hero-sub {{
    font-size: 13.5px;
    color: #57534e;
    line-height: 1.45;
  }}
  .hero-sub strong {{ color: #171821; font-weight: 700; }}

  /* Right Interactive Animated Pipeline Deck */
  .pipeline-wrap {{
    position: relative;
    z-index: 2;
    display: flex;
    flex-direction: column;
    align-items: flex-end;
    gap: 8px;
    flex-shrink: 0;
  }}
  .pipeline-track {{
    position: relative;
    display: flex;
    align-items: center;
    gap: 12px;
  }}
  .connector-svg {{
    position: absolute;
    top: 50%;
    left: 30px;
    right: 30px;
    height: 16px;
    transform: translateY(-50%);
    z-index: 0;
    pointer-events: none;
    width: calc(100% - 60px);
  }}
  .flow-line {{
    stroke: #fdba74;
    stroke-width: 2.2;
    stroke-dasharray: 6 6;
    animation: dashFlow 1.15s linear infinite;
  }}
  @keyframes dashFlow {{
    to {{ stroke-dashoffset: -12; }}
  }}
  .stage-card {{
    position: relative;
    z-index: 2;
    background: #ffffff;
    border: 1.5px solid #efe5da;
    border-radius: 16px;
    padding: 10px 13px;
    display: flex;
    align-items: center;
    gap: 10px;
    min-width: 156px;
    cursor: pointer;
    box-shadow: 0 6px 16px rgba(23, 24, 33, 0.045);
    transition: border-color 0.22s ease, box-shadow 0.22s ease;
    will-change: transform;
  }}
  .stage-card.active,
  .stage-card:hover {{
    border-color: #f97316;
    box-shadow: 0 0 0 4px rgba(249, 115, 22, 0.14), 0 10px 22px rgba(23, 24, 33, 0.09);
  }}
  .s-icon {{
    width: 34px;
    height: 34px;
    border-radius: 10px;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
    position: relative;
  }}
  .s-icon.mint {{ background: #dcfce7; color: #16a34a; }}
  .s-icon.peach {{ background: #ffedd5; color: #ea580c; }}
  .s-icon.indigo {{ background: #ede9fe; color: #4c4975; }}
  .stage-card.active .s-icon::after {{
    content: "";
    position: absolute;
    inset: -3px;
    border-radius: 12px;
    border: 1.5px solid currentColor;
    opacity: 0.4;
    animation: pingRing 1.5s ease-out infinite;
  }}
  @keyframes pingRing {{
    0% {{ transform: scale(0.95); opacity: 0.55; }}
    100% {{ transform: scale(1.18); opacity: 0; }}
  }}
  .mini-bars {{
    display: flex;
    align-items: flex-end;
    gap: 2.5px;
    height: 16px;
  }}
  .mini-bars span {{
    width: 3.5px;
    border-radius: 2px;
    background: #ea580c;
    transition: height 0.4s ease;
  }}
  .s-txt {{
    display: flex;
    flex-direction: column;
    line-height: 1.22;
  }}
  .s-step {{
    font-size: 9px;
    font-weight: 800;
    letter-spacing: 0.06em;
    color: #e86a17;
    text-transform: uppercase;
  }}
  .s-title {{
    font-size: 12px;
    font-weight: 800;
    color: #171821;
    white-space: nowrap;
  }}
  .s-sub {{
    font-size: 10px;
    font-weight: 600;
    color: #78716c;
    white-space: nowrap;
  }}
  .telemetry-ticker {{
    background: #fff9f2;
    border: 1px solid #fed7aa;
    border-radius: 999px;
    padding: 4px 13px;
    font-size: 11px;
    font-weight: 700;
    color: #9a3412;
    display: inline-flex;
    align-items: center;
    gap: 7px;
  }}
  @media (max-width: 980px) {{
    .pipeline-wrap {{ display: none; }}
  }}
</style>
</head>
<body>
  <div class="hero-shell" id="heroShell">
    <div class="hero-aura"></div>
    <div class="hero-left">
      <div class="eyebrow-row">
        <span class="eyebrow-pill"><span class="pulse-dot"></span>COGNOSPACE ANALYTICS · STEAM STUDIO 3.0</span>
        <span class="school-chip" id="schoolChip"></span>
      </div>
      <h1 class="hero-title">
        Monthly STEAM <span class="hl-orange">Delivery</span> Dashboard <span class="hl-indigo">Studio</span>.
      </h1>
      <p class="hero-sub">
        <strong>Validate school trackers</strong>, explore <strong>live interactive metrics</strong>, and export <strong>A3 Executive PDFs</strong> synced to one master curriculum.
      </p>
    </div>

    <div class="pipeline-wrap">
      <div class="pipeline-track">
        <svg class="connector-svg" viewBox="0 0 360 16" preserveAspectRatio="none">
          <line class="flow-line" x1="0" y1="8" x2="360" y2="8" />
        </svg>

        <div class="stage-card" data-idx="0">
          <div class="s-icon mint">
            <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round">
              <polyline points="20 6 9 17 4 12"></polyline>
            </svg>
          </div>
          <div class="s-txt">
            <span class="s-step">Stage 01</span>
            <span class="s-title">Smart Validator</span>
            <span class="s-sub">Dates &amp; Spellings</span>
          </div>
        </div>

        <div class="stage-card" data-idx="1">
          <div class="s-icon peach">
            <div class="mini-bars" id="heroMiniBars">
              <span style="height:55%"></span>
              <span style="height:95%"></span>
              <span style="height:70%"></span>
            </div>
          </div>
          <div class="s-txt">
            <span class="s-step">Stage 02</span>
            <span class="s-title">Live Studio</span>
            <span class="s-sub">Interactive Charts</span>
          </div>
        </div>

        <div class="stage-card" data-idx="2">
          <div class="s-icon indigo">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor">
              <polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"></polygon>
            </svg>
          </div>
          <div class="s-txt">
            <span class="s-step">Stage 03</span>
            <span class="s-title">A3 Executive PDF</span>
            <span class="s-sub">Report + Gallery</span>
          </div>
        </div>
      </div>

      <div class="telemetry-ticker">
        <span>✦</span>
        <span id="tickerMsg">Pipeline Ready · Upload school_feedback.xlsx to begin</span>
      </div>
    </div>
  </div>

  <script>
    (function() {{
      const CFG = {cfg_json};
      const cards = Array.from(document.querySelectorAll(".stage-card"));
      const tickerMsg = document.getElementById("tickerMsg");
      const schoolChip = document.getElementById("schoolChip");
      const miniBars = Array.from(document.querySelectorAll("#heroMiniBars span"));
      const shell = document.getElementById("heroShell");

      if (CFG.school) {{
        schoolChip.style.display = "inline-flex";
        schoolChip.textContent = "🏫 " + CFG.school;
      }}

      const defaultNotes = [
        "Stage 01 · Auto-verifies DD/MM/YYYY dates, Done cells & official curriculum spellings",
        "Stage 02 · Real-time Altair grade velocity, sub-module donut & module mix slicers",
        "Stage 03 · Renders print-ready A3 Landscape Executive PDF + photo gallery & syncs Master DB"
      ];

      let curStage = CFG.activeStage >= 0 ? CFG.activeStage : 0;
      const lockedBySession = CFG.activeStage >= 0;
      let hovered = false;

      function setStage(idx, customNote) {{
        curStage = idx;
        cards.forEach((c, i) => c.classList.toggle("active", i === idx));
        tickerMsg.textContent = customNote || defaultNotes[idx];
        const barSets = [[45, 85, 62], [82, 52, 100], [65, 95, 78]];
        const bs = barSets[idx % barSets.length];
        miniBars.forEach((b, bi) => {{ b.style.height = bs[bi] + "%"; }});
      }}

      setStage(curStage, CFG.statusText || defaultNotes[curStage]);

      cards.forEach((card, idx) => {{
        card.addEventListener("mouseenter", () => {{
          hovered = true;
          setStage(idx, defaultNotes[idx]);
        }});
        card.addEventListener("click", () => {{
          hovered = true;
          setStage(idx, defaultNotes[idx]);
        }});
        card.addEventListener("mouseleave", () => {{
          hovered = false;
          if (lockedBySession) {{
            setStage(CFG.activeStage, CFG.statusText || defaultNotes[CFG.activeStage]);
          }}
        }});
      }});

      setInterval(() => {{
        if (!hovered && !lockedBySession) {{
          setStage((curStage + 1) % 3);
        }} else if (!hovered && lockedBySession) {{
          miniBars.forEach((b) => {{
            b.style.height = (42 + Math.round(Math.random() * 56)) + "%";
          }});
        }}
      }}, 2600);

      let tx = 0, ty = 0, cx = 0, cy = 0;
      shell.addEventListener("mousemove", (e) => {{
        const r = shell.getBoundingClientRect();
        tx = ((e.clientX - r.left) / r.width - 0.5) * 2;
        ty = ((e.clientY - r.top) / r.height - 0.5) * 2;
      }});
      shell.addEventListener("mouseleave", () => {{ tx = 0; ty = 0; }});

      function animate(now) {{
        const t = now * 0.002;
        cx += (tx - cx) * 0.08;
        cy += (ty - cy) * 0.08;
        cards.forEach((card, i) => {{
          const bob = Math.sin(t + i * 1.4) * 2.4;
          const lift = card.classList.contains("active") ? -2.5 : 0;
          card.style.transform = `translate3d(${{cx * (3 + i)}}px, ${{bob + lift + cy * 2.5}}px, 0)`;
        }});
        requestAnimationFrame(animate);
      }}
      requestAnimationFrame(animate);
    }})();
  </script>
</body>
</html>"""
    components.html(hero_html, height=height, scrolling=False)


def render_animated_kpi_cards(
    cards: list[dict[str, Any]],
    default_hint: str = "Hover or tap any KPI card above to inspect its exact Excel calculation rule",
    show_formula_bar: bool = True,
    height: int = 174,
) -> None:
    """
    Renders a responsive row of CognoQuest-styled floating white KPI cards with:
      - 60fps requestAnimationFrame cubic-ease-out number count-up
      - Staggered card entrance & tactile orange-halo hover elevation
      - Animated SVG circular progress ring on percentage cards (ring_pct)
      - Animated bottom accent progress bar
      - Optional zero-clipping interactive formula telemetry bar below the cards
    """
    payload = json.dumps({
        "cards": cards,
        "defaultHint": default_hint,
        "showBar": show_formula_bar,
    })
    kpi_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<style>
  @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@500;600;700;800&display=swap');
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 100%;
    height: 100%;
    background: transparent !important;
    overflow: hidden;
    font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
    user-select: none;
  }}
  .deck-wrap {{
    padding: 6px 2px 8px 2px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }}
  .kpi-grid {{
    display: grid;
    gap: 13px;
    width: 100%;
  }}
  .kpi-card {{
    position: relative;
    background: #ffffff;
    border: 1.5px solid #efe4d8;
    border-radius: 18px;
    padding: 13px 15px 14px 15px;
    box-shadow: 0 6px 18px rgba(23, 24, 33, 0.04);
    overflow: hidden;
    cursor: pointer;
    opacity: 0;
    transform: translateY(10px);
    animation: cardEnter 0.5s cubic-bezier(0.22, 1, 0.36, 1) forwards;
    transition: transform 0.2s cubic-bezier(0.22, 1, 0.36, 1), border-color 0.2s ease, box-shadow 0.2s ease;
  }}
  @keyframes cardEnter {{
    to {{ opacity: 1; transform: translateY(0); }}
  }}
  .kpi-card:hover,
  .kpi-card.active {{
    transform: translateY(-3px) !important;
    border-color: #fb923c;
    box-shadow: 0 0 0 4px rgba(249, 115, 22, 0.13), 0 12px 26px rgba(23, 24, 33, 0.09);
  }}
  .kpi-top {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 8px;
  }}
  .kpi-lbl-wrap {{
    display: flex;
    align-items: center;
    gap: 8px;
    min-width: 0;
  }}
  .kpi-ico {{
    width: 30px;
    height: 30px;
    border-radius: 9px;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }}
  .kpi-ico.sky     {{ background: #e0f2fe; color: #0284c7; }}
  .kpi-ico.orange  {{ background: #ffedd5; color: #ea580c; }}
  .kpi-ico.indigo  {{ background: #ede9fe; color: #4c4975; }}
  .kpi-ico.rose    {{ background: #ffe4e6; color: #e11d48; }}
  .kpi-ico.emerald {{ background: #dcfce7; color: #16a34a; }}

  .kpi-lbl {{
    font-size: 12px;
    font-weight: 700;
    color: #57534e;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }}
  .kpi-qmark {{
    width: 18px;
    height: 18px;
    border-radius: 50%;
    background: #faf5ef;
    border: 1px solid #e7ded4;
    color: #78716c;
    font-size: 10px;
    font-weight: 800;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
    transition: background 0.2s ease, color 0.2s ease;
  }}
  .kpi-card:hover .kpi-qmark,
  .kpi-card.active .kpi-qmark {{
    background: #ea580c;
    border-color: #ea580c;
    color: #ffffff;
  }}
  .kpi-main {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }}
  .kpi-val-group {{
    display: flex;
    align-items: baseline;
    gap: 7px;
    flex-wrap: wrap;
    min-width: 0;
  }}
  .kpi-val {{
    font-size: 26px;
    font-weight: 800;
    color: #171821;
    line-height: 1.08;
    letter-spacing: -0.025em;
    font-variant-numeric: tabular-nums;
  }}
  .kpi-badge {{
    font-size: 11px;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 999px;
    background: #fff7ed;
    border: 1px solid #fed7aa;
    color: #c2410c;
    white-space: nowrap;
  }}
  .ring-box {{
    position: relative;
    width: 42px;
    height: 42px;
    flex-shrink: 0;
  }}
  .ring-svg {{
    width: 42px;
    height: 42px;
    transform: rotate(-90deg);
  }}
  .ring-bg {{
    fill: none;
    stroke: #ece6df;
    stroke-width: 5;
  }}
  .ring-fg {{
    fill: none;
    stroke: #16a34a;
    stroke-width: 5;
    stroke-linecap: round;
    transition: stroke-dashoffset 0.95s cubic-bezier(0.22, 1, 0.36, 1);
  }}
  .kpi-bar-track {{
    position: absolute;
    left: 0;
    right: 0;
    bottom: 0;
    height: 3.5px;
    background: #f5efe8;
  }}
  .kpi-bar-fill {{
    height: 100%;
    width: 0%;
    border-radius: 0 3px 3px 0;
    transition: width 0.9s cubic-bezier(0.22, 1, 0.36, 1);
  }}
  .kpi-bar-fill.sky     {{ background: #0284c7; }}
  .kpi-bar-fill.orange  {{ background: #ea580c; }}
  .kpi-bar-fill.indigo  {{ background: #4c4975; }}
  .kpi-bar-fill.rose    {{ background: #e11d48; }}
  .kpi-bar-fill.emerald {{ background: #16a34a; }}

  .formula-bar {{
    background: rgba(255, 249, 242, 0.95);
    border: 1px solid #fed7aa;
    border-radius: 999px;
    padding: 6px 15px;
    font-size: 11.5px;
    font-weight: 600;
    color: #7c2d12;
    display: flex;
    align-items: center;
    gap: 8px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }}
  .formula-spark {{
    color: #ea580c;
    font-weight: 800;
    flex-shrink: 0;
  }}
  .formula-txt {{
    overflow: hidden;
    text-overflow: ellipsis;
  }}
  @media (max-width: 820px) {{
    .kpi-val {{ font-size: 20px; }}
    .kpi-card {{ padding: 10px 11px; }}
  }}
</style>
</head>
<body>
  <div class="deck-wrap">
    <div class="kpi-grid" id="kpiGrid"></div>
    <div class="formula-bar" id="formulaBar" style="display:none;">
      <span class="formula-spark">✦</span>
      <span class="formula-txt" id="formulaTxt"></span>
    </div>
  </div>

  <script>
    (function() {{
      const DATA = {payload};
      const cards = DATA.cards || [];
      const grid = document.getElementById("kpiGrid");
      const formulaBar = document.getElementById("formulaBar");
      const formulaTxt = document.getElementById("formulaTxt");
      const esc = (s) => String(s || "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");

      grid.style.gridTemplateColumns = `repeat(${{Math.max(1, cards.length)}}, minmax(0, 1fr))`;

      if (DATA.showBar) {{
        formulaBar.style.display = "flex";
        formulaTxt.textContent = DATA.defaultHint;
      }}

      const ICONS = {{
        layers: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>',
        sparkles: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="m12 3-1.9 5.8a2 2 0 0 1-1.3 1.3L3 12l5.8 1.9a2 2 0 0 1 1.3 1.3L12 21l1.9-5.8a2 2 0 0 1 1.3-1.3L21 12l-5.8-1.9a2 2 0 0 1-1.3-1.3Z"/></svg>',
        calendar: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><rect width="18" height="18" x="3" y="4" rx="2"/><line x1="16" x2="16" y1="2" y2="6"/><line x1="8" x2="8" y1="2" y2="6"/><line x1="3" x2="21" y2="10" y1="10"/><path d="m9 16 2 2 4-4"/></svg>',
        alert: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="12" x2="12" y1="8" y2="12"/><line x1="12" x2="12.01" y1="16" y2="16"/></svg>',
        ring: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>'
      }};

      function countUp(el, target, suffix, duration) {{
        const start = performance.now();
        const isFloat = !Number.isInteger(target);
        function step(now) {{
          const p = Math.min(1, (now - start) / duration);
          const eased = 1 - Math.pow(1 - p, 3);
          const cur = target * eased;
          const formatted = isFloat ? cur.toFixed(1) : Math.round(cur).toLocaleString();
          el.textContent = formatted + (suffix || "");
          if (p < 1) requestAnimationFrame(step);
        }}
        requestAnimationFrame(step);
      }}

      cards.forEach((c, idx) => {{
        const accent = c.accent || "orange";
        const cardEl = document.createElement("div");
        cardEl.className = "kpi-card";
        cardEl.style.animationDelay = `${{idx * 65}}ms`;

        const hasRing = typeof c.ring_pct === "number";
        const C = 2 * Math.PI * 16;
        const ringHtml = hasRing
          ? `<div class="ring-box">
               <svg class="ring-svg" viewBox="0 0 42 42">
                 <circle class="ring-bg" cx="21" cy="21" r="16"></circle>
                 <circle class="ring-fg" id="ringFg_${{idx}}" cx="21" cy="21" r="16"
                   stroke-dasharray="${{C.toFixed(2)}}" stroke-dashoffset="${{C.toFixed(2)}}"></circle>
               </svg>
             </div>`
          : "";

        const badgeHtml = c.badge ? `<span class="kpi-badge">${{esc(c.badge)}}</span>` : "";
        const qmarkHtml = c.help ? `<span class="kpi-qmark" title="${{esc(c.help)}}">?</span>` : "";

        cardEl.innerHTML = `
          <div class="kpi-top">
            <div class="kpi-lbl-wrap">
              <div class="kpi-ico ${{esc(accent)}}">${{ICONS[c.icon] || ICONS.sparkles}}</div>
              <span class="kpi-lbl">${{esc(c.label)}}</span>
            </div>
            ${{qmarkHtml}}
          </div>
          <div class="kpi-main">
            <div class="kpi-val-group">
              <span class="kpi-val" id="kpiVal_${{idx}}">0</span>
              ${{badgeHtml}}
            </div>
            ${{ringHtml}}
          </div>
          <div class="kpi-bar-track">
            <div class="kpi-bar-fill ${{esc(accent)}}" id="kpiBar_${{idx}}"></div>
          </div>
        `;

        grid.appendChild(cardEl);

        const valEl = document.getElementById(`kpiVal_${{idx}}`);
        const barEl = document.getElementById(`kpiBar_${{idx}}`);

        setTimeout(() => {{
          countUp(valEl, Number(c.value) || 0, c.suffix || "", 780);
          const barPct = hasRing ? Math.min(100, Math.max(8, c.ring_pct)) : 100;
          barEl.style.width = barPct + "%";
          if (hasRing) {{
            const ringFg = document.getElementById(`ringFg_${{idx}}`);
            const pct = Math.min(100, Math.max(0, Number(c.ring_pct) || 0));
            ringFg.style.strokeDashoffset = String(C * (1 - pct / 100));
          }}
        }}, 80 + idx * 65);

        if (DATA.showBar && c.help) {{
          const showHelp = () => {{
            Array.from(grid.children).forEach(ch => ch.classList.remove("active"));
            cardEl.classList.add("active");
            formulaTxt.innerHTML = `<strong>${{esc(c.label)}}:</strong> ${{esc(c.help)}}`;
          }};
          cardEl.addEventListener("mouseenter", showHelp);
          cardEl.addEventListener("click", showHelp);
          cardEl.addEventListener("mouseleave", () => {{
            cardEl.classList.remove("active");
            formulaTxt.textContent = DATA.defaultHint;
          }});
        }}
      }});
    }})();
  </script>
</body>
</html>"""
    components.html(kpi_html, height=height, scrolling=False)


def enforce_org_login() -> dict[str, str]:
    """
    Requires Google OAuth login and strictly restricts access to official
    organization domain emails (e.g., @cognospace.in).
    Styled in the warm cream dotted CognoQuest Studio design language.
    """
    if "auth" not in st.secrets:
        return {"email": "local-dev@cognospace.in", "name": "Local Developer", "picture": ""}

    allowed_domain = str(st.secrets["auth"].get("allowed_domain", "cognospace.in")).strip().lower()
    allowed_emails = {
        str(e).strip().lower()
        for e in st.secrets["auth"].get("allowed_emails", [])
        if str(e).strip()
    }

    if not st.user.is_logged_in:
        ui_logo_uri = _get_ui_logo_data_uri()
        brand_logo_html = (
            f'<img src="{ui_logo_uri}" alt="CognoSpace" style="height:52px; width:auto; display:block; margin-bottom:1.6rem;" />'
            if ui_logo_uri
            else '<div style="font-size:1.45rem; font-weight:800; color:#171821; margin-bottom:1.5rem;"><span style="color:#ea580c;">✦</span> CognoSpace</div>'
        )

        st.markdown(
            """
            <style>
            @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@500;600;700;800&display=swap');

            header[data-testid="stHeader"],
            div[data-testid="stToolbar"],
            div[data-testid="stDecoration"] {
                display: none !important;
            }
            div[data-testid="stCustomComponentV1"],
            div[data-testid="stCustomComponentV1"] > iframe,
            iframe {
                background: transparent !important;
                border: none !important;
            }
            .stApp,
            section[data-testid="stMain"] {
                background-color: #fffaf5 !important;
                background-image:
                    radial-gradient(circle at 72% 28%, rgba(251, 146, 60, 0.16) 0%, rgba(251, 146, 60, 0) 52%),
                    radial-gradient(rgba(234, 88, 12, 0.14) 1.15px, transparent 1.15px) !important;
                background-size: 100% 100%, 24px 24px !important;
                font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif !important;
                margin: 0 !important;
                padding: 0 !important;
            }
            .block-container,
            div[data-testid="stMainBlockContainer"] {
                padding: 2.2rem 3.5rem !important;
                margin: 0 auto !important;
                max-width: 1320px !important;
            }
            div[data-testid="stMainBlockContainer"] > div[data-testid="stVerticalBlock"] > div.element-container:first-child {
                display: none !important;
            }
            div[data-testid="stHorizontalBlock"] {
                align-items: center !important;
                min-height: 88vh !important;
            }
            .cq-pill-eyebrow {
                display: inline-flex;
                align-items: center;
                gap: 8px;
                background: #ffffff;
                border: 1px solid #fed7aa;
                color: #d95d16;
                padding: 6px 16px;
                border-radius: 999px;
                font-size: 0.74rem;
                font-weight: 800;
                letter-spacing: 0.08em;
                text-transform: uppercase;
                box-shadow: 0 2px 10px rgba(234, 88, 12, 0.08);
                margin-bottom: 1.25rem;
            }
            .cq-hero-h1 {
                font-family: 'Plus Jakarta Sans', sans-serif;
                font-size: clamp(2.25rem, 3.6vw, 3.35rem);
                font-weight: 800;
                line-height: 1.1;
                letter-spacing: -0.035em;
                color: #171821 !important;
                margin: 0 0 1.1rem 0;
            }
            .cq-orange-word {
                color: #e86a17 !important;
                position: relative;
                display: inline-block;
            }
            .cq-orange-word::after {
                content: "";
                position: absolute;
                left: 0;
                right: 0;
                bottom: -3px;
                height: 5px;
                background: linear-gradient(90deg, #f97316, #ea580c);
                border-radius: 99px;
            }
            .cq-indigo-word {
                color: #4c4975 !important;
            }
            .cq-hero-lead {
                font-size: 1.02rem;
                line-height: 1.65;
                color: #57534e !important;
                margin: 0 0 0.3rem 0;
                max-width: 530px;
            }
            .cq-hero-lead strong {
                color: #171821 !important;
                font-weight: 700;
            }
            .cq-stats-strip {
                display: flex;
                align-items: center;
                gap: 2.2rem;
                margin-top: 0.3rem;
                padding-top: 1.1rem;
                border-top: 1px solid rgba(234, 88, 12, 0.14);
            }
            .cq-stat-item {
                padding-right: 1.8rem;
                border-right: 1px solid #e7ded5;
            }
            .cq-stat-item:last-child {
                border-right: none;
            }
            .cq-stat-num {
                font-size: 1.65rem;
                font-weight: 800;
                color: #171821;
                line-height: 1.1;
            }
            .cq-stat-num.orange {
                color: #e86a17;
            }
            .cq-stat-lbl {
                font-size: 0.76rem;
                font-weight: 600;
                color: #78716c;
                margin-top: 2px;
            }
            .cq-login-card {
                background: #ffffff;
                border: 1px solid #f0e4d8;
                border-radius: 24px;
                padding: 2.4rem 2.2rem 1.8rem 2.2rem;
                box-shadow: 0 20px 50px rgba(23, 24, 33, 0.07), 0 4px 14px rgba(234, 88, 12, 0.05);
                max-width: 420px;
                margin: 0 auto;
            }
            .cq-shield-box {
                width: 48px;
                height: 48px;
                border-radius: 14px;
                background: #fff3e6;
                border: 1px solid #fed7aa;
                display: flex;
                align-items: center;
                justify-content: center;
                margin-bottom: 1.25rem;
            }
            /* Signature CognoQuest Orange Halo CTA Button on Right Column */
            div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"]:last-child div.stButton {
                max-width: 420px;
                margin: -0.6rem auto 0 auto;
            }
            div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"]:last-child div.stButton > button {
                background: linear-gradient(180deg, #f2751f 0%, #de5d0b 100%) !important;
                color: #ffffff !important;
                border: none !important;
                border-radius: 16px !important;
                padding: 0.85rem 1.4rem !important;
                font-weight: 700 !important;
                font-size: 0.98rem !important;
                box-shadow: 0 0 0 6px rgba(234, 88, 12, 0.16), 0 10px 24px rgba(222, 93, 11, 0.28) !important;
                transition: all 0.2s cubic-bezier(0.22, 1, 0.36, 1) !important;
            }
            div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"]:last-child div.stButton > button p {
                color: #ffffff !important;
                font-weight: 700 !important;
                font-size: 0.96rem !important;
            }
            div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"]:last-child div.stButton > button:hover {
                transform: translateY(-2px) !important;
                box-shadow: 0 0 0 8px rgba(234, 88, 12, 0.22), 0 14px 28px rgba(222, 93, 11, 0.34) !important;
            }
            @media (max-width: 900px) {
                .block-container,
                div[data-testid="stMainBlockContainer"] {
                    padding: 1.5rem 1.25rem !important;
                }
            }
            </style>
            """,
            unsafe_allow_html=True,
        )

        left_col, right_col = st.columns([1.2, 0.85], gap="large")

        with left_col:
            st.markdown(
                f"""
                <div>
                    {brand_logo_html}
                    <div class="cq-pill-eyebrow">✦ COGNOSPACE ANALYTICS · STEAM STUDIO 3.0</div>
                    <h1 class="cq-hero-h1">
                        Turn school trackers into <span class="cq-orange-word">live</span><br>
                        STEAM <span class="cq-indigo-word">Dashboards</span>.
                    </h1>
                    <p class="cq-hero-lead">
                        <strong>Validate Excel logs</strong>, explore <strong>interactive grade analytics</strong>,
                        and export executive <strong>A3 PDF reports</strong> synced to one master curriculum.
                    </p>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if render_animated_login_hero is not None:
                render_animated_login_hero(height=385)
            else:
                st.markdown(
                    f'<div style="max-width:560px;">{_build_login_hero_visual()}</div>',
                    unsafe_allow_html=True,
                )
            st.markdown(
                """
                <div class="cq-stats-strip">
                    <div class="cq-stat-item">
                        <div class="cq-stat-num orange">200+</div>
                        <div class="cq-stat-lbl">Partner Schools</div>
                    </div>
                    <div class="cq-stat-item">
                        <div class="cq-stat-num">650+</div>
                        <div class="cq-stat-lbl">STEAM Activities</div>
                    </div>
                    <div class="cq-stat-item">
                        <div class="cq-stat-num">1-Click</div>
                        <div class="cq-stat-lbl">A3 Executive PDF</div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        with right_col:
            st.markdown(
                f"""
                <div class="cq-login-card">
                    <div class="cq-shield-box">
                        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#ea580c" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                            <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>
                            <path d="m9 12 2 2 4-4"/>
                        </svg>
                    </div>
                    <div style="display:inline-block; background:#171821; color:#ffffff; font-size:0.7rem; font-weight:700; padding:4px 11px; border-radius:999px; margin-bottom:0.8rem; letter-spacing:0.04em;">
                        EDUCATOR WORKSPACE
                    </div>
                    <h2 style="font-size:1.75rem; font-weight:800; color:#171821; margin:0 0 0.4rem 0; letter-spacing:-0.025em;">
                        Welcome aboard
                    </h2>
                    <p style="font-size:0.92rem; color:#78716c; line-height:1.55; margin:0 0 1.4rem 0;">
                        Sign in with your verified <strong>@{allowed_domain}</strong> Google Workspace account to launch the studio.
                    </p>
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.button(
                "Continue with Google  →",
                on_click=st.login,
                use_container_width=True,
            )
            st.markdown(
                f"""
                <div style="max-width:400px; margin:1.1rem auto 0 auto; text-align:center; font-size:0.76rem; color:#78716c; line-height:1.5;">
                    Restricted to authorized <strong>@{allowed_domain}</strong> educators &amp; academic leads.
                </div>
                """,
                unsafe_allow_html=True,
            )

        st.stop()

    user_email = str(getattr(st.user, "email", "") or "").strip().lower()
    user_name = str(getattr(st.user, "name", "") or user_email).strip()
    user_picture = str(getattr(st.user, "picture", "") or "").strip()

    is_authorized = user_email.endswith(f"@{allowed_domain}") or (user_email in allowed_emails)
    if not is_authorized:
        st.error(
            f"🚫 **Access Denied — Unauthorized Account (`{user_email}`):**\n\n"
            f"Only official **`@{allowed_domain}`** organization email accounts can access this portal. "
            "Please sign out and log in with your CognoSpace Google account."
        )
        st.button("🔄 Switch to CognoSpace Account (Sign Out)", on_click=st.logout, type="primary")
        st.stop()

    return {"email": user_email, "name": user_name, "picture": user_picture}


current_user = enforce_org_login()

# ── CognoQuest Studio-Inspired Design System ──
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@500;600;700;800&display=swap');

    header[data-testid="stHeader"] {
        background: transparent !important;
        height: 0.5rem !important;
    }
    div[data-testid="stDecoration"] {
        display: none !important;
    }
    div[data-testid="stCustomComponentV1"],
    div[data-testid="stCustomComponentV1"] > iframe {
        background: transparent !important;
        border: none !important;
    }

    /* Warm Cream Micro-Dot Canvas (CognoQuest Signature Background) */
    .stApp {
        background-color: #fffaf5 !important;
        background-image:
            radial-gradient(circle at 85% 14%, rgba(251, 146, 60, 0.14) 0%, rgba(251, 146, 60, 0) 46%),
            radial-gradient(rgba(232, 106, 23, 0.13) 1.1px, transparent 1.1px) !important;
        background-size: 100% 100%, 24px 24px !important;
        font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif !important;
        color: #171821 !important;
    }

    div[data-testid="stMainBlockContainer"] {
        padding-top: 1.4rem !important;
        padding-bottom: 3rem !important;
        max-width: 1340px !important;
    }

    h1, h2, h3, h4, h5 {
        font-family: 'Plus Jakarta Sans', sans-serif !important;
        color: #171821 !important;
        letter-spacing: -0.025em !important;
    }

    /* Top Account Popover Trigger: Dark Charcoal Pill like 'User mode ->' in CognoQuest */
    div[data-testid="stPopover"] > button {
        background: #171821 !important;
        color: #ffffff !important;
        border: 1.5px solid #171821 !important;
        border-radius: 999px !important;
        padding: 0.46rem 1.15rem !important;
        font-weight: 700 !important;
        font-size: 0.84rem !important;
        box-shadow: 0 4px 14px rgba(23, 24, 33, 0.14) !important;
        transition: all 0.2s cubic-bezier(0.22, 1, 0.36, 1) !important;
    }
    div[data-testid="stPopover"] > button p,
    div[data-testid="stPopover"] > button span {
        color: #ffffff !important;
    }
    div[data-testid="stPopover"] > button:hover {
        background: #e86a17 !important;
        border-color: #e86a17 !important;
        box-shadow: 0 0 0 4px rgba(232, 106, 23, 0.18), 0 8px 20px rgba(232, 106, 23, 0.28) !important;
        transform: translateY(-1px) !important;
    }

    /* Segmented Floating Pill Navigation Tabs */
    div[data-testid="stTabs"] [data-baseweb="tab-list"] {
        background: #ffffff !important;
        border: 1px solid #efe4d7 !important;
        border-radius: 18px !important;
        padding: 6px 8px !important;
        gap: 6px !important;
        box-shadow: 0 6px 20px rgba(23, 24, 33, 0.04) !important;
        margin-bottom: 1.2rem !important;
    }
    div[data-testid="stTabs"] [data-baseweb="tab-highlight"],
    div[data-testid="stTabs"] [data-baseweb="tab-border"] {
        display: none !important;
    }
    div[data-testid="stTabs"] button[role="tab"] {
        border-radius: 12px !important;
        padding: 0.55rem 1.05rem !important;
        font-weight: 700 !important;
        font-size: 0.88rem !important;
        color: #57534e !important;
        background: transparent !important;
        border: none !important;
        transition: all 0.18s ease !important;
    }
    div[data-testid="stTabs"] button[role="tab"]:hover {
        color: #e86a17 !important;
        background: #fff8f1 !important;
    }
    div[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {
        background: linear-gradient(180deg, #ef741d 0%, #dc5f0d 100%) !important;
        color: #ffffff !important;
        box-shadow: 0 4px 12px rgba(220, 95, 13, 0.25) !important;
    }
    div[data-testid="stTabs"] button[role="tab"][aria-selected="true"] p {
        color: #ffffff !important;
        font-weight: 700 !important;
    }

    /* Step Badges (CognoQuest White & Apricot Eyebrow Pill) */
    .step-badge {
        background-color: #fff9f2;
        color: #d95d16;
        border: 1px solid #fed7aa;
        padding: 5px 14px;
        border-radius: 999px;
        font-weight: 800;
        font-size: 0.73rem;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        display: inline-flex;
        align-items: center;
        gap: 6px;
        box-shadow: 0 2px 8px rgba(234, 88, 12, 0.07);
        margin-bottom: 0.45rem;
    }
    .step-badge::before {
        content: "✦";
        color: #ea580c;
    }

    /* Tactile Primary CTA Buttons (Signature Orange + Peach Halo) */
    div.stButton > button[kind="primary"],
    div.stDownloadButton > button[kind="primary"] {
        background: linear-gradient(180deg, #f2751f 0%, #dc5e0c 100%) !important;
        color: #ffffff !important;
        border: none !important;
        border-radius: 16px !important;
        padding: 0.78rem 1.45rem !important;
        font-weight: 700 !important;
        font-size: 0.96rem !important;
        box-shadow: 0 0 0 5px rgba(234, 88, 12, 0.15), 0 8px 22px rgba(220, 94, 12, 0.26) !important;
        transition: all 0.2s cubic-bezier(0.22, 1, 0.36, 1) !important;
    }
    div.stButton > button[kind="primary"] p,
    div.stDownloadButton > button[kind="primary"] p {
        color: #ffffff !important;
        font-weight: 700 !important;
    }
    div.stButton > button[kind="primary"]:hover:not(:disabled),
    div.stDownloadButton > button[kind="primary"]:hover:not(:disabled) {
        transform: translateY(-2px) !important;
        box-shadow: 0 0 0 7px rgba(234, 88, 12, 0.22), 0 12px 26px rgba(220, 94, 12, 0.34) !important;
    }
    div.stDownloadButton > button:disabled {
        background: #e7e5e4 !important;
        color: #78716c !important;
        box-shadow: none !important;
    }

    /* Tactile Secondary Card Buttons */
    div.stButton > button[kind="secondary"],
    div.stDownloadButton > button[kind="secondary"] {
        background: #ffffff !important;
        color: #171821 !important;
        border: 1px solid #e7ded4 !important;
        border-radius: 14px !important;
        padding: 0.58rem 1.1rem !important;
        font-weight: 700 !important;
        box-shadow: 0 3px 10px rgba(23, 24, 33, 0.04) !important;
        transition: all 0.18s ease !important;
    }
    div.stButton > button[kind="secondary"]:hover,
    div.stDownloadButton > button[kind="secondary"]:hover {
        border-color: #f59e0b !important;
        background: #fffaf4 !important;
        color: #d95d16 !important;
        transform: translateY(-1px) !important;
        box-shadow: 0 6px 16px rgba(234, 88, 12, 0.1) !important;
    }

    /* Floating White KPI Metric Cards (Fallback / Guide Reference) */
    div[data-testid="stMetric"] {
        background: #ffffff !important;
        border: 1px solid #efe4d8 !important;
        border-radius: 18px !important;
        padding: 1rem 1.15rem !important;
        box-shadow: 0 6px 20px rgba(23, 24, 33, 0.04) !important;
        transition: transform 0.18s ease, box-shadow 0.18s ease !important;
    }
    div[data-testid="stMetric"]:hover {
        transform: translateY(-2px);
        border-color: #fed7aa !important;
        box-shadow: 0 10px 26px rgba(234, 88, 12, 0.09) !important;
    }
    div[data-testid="stMetricValue"] {
        color: #171821 !important;
        font-weight: 800 !important;
    }
    div[data-testid="stMetricLabel"] p {
        color: #57534e !important;
        font-weight: 700 !important;
    }

    /* Styled File Uploaders, Expanders & Bordered Studio Cards */
    div[data-testid="stFileUploader"] section {
        background: #fffcf9 !important;
        border: 1.5px dashed #f3c697 !important;
        border-radius: 16px !important;
    }
    div[data-testid="stExpander"] {
        background: #ffffff !important;
        border: 1px solid #efe4d8 !important;
        border-radius: 16px !important;
        box-shadow: 0 4px 14px rgba(23, 24, 33, 0.03) !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"] {
        background: #ffffff !important;
        border: 1px solid #efe4d8 !important;
        border-radius: 20px !important;
        padding: 1.25rem 1.4rem !important;
        box-shadow: 0 8px 24px rgba(23, 24, 33, 0.035) !important;
    }

    /* Info & Advisor Cards */
    .info-card {
        background-color: #ffffff;
        color: #171821 !important;
        border: 1px solid #efe4d8;
        border-left: 4px solid #4c4975;
        padding: 1rem 1.25rem;
        border-radius: 14px;
        margin-bottom: 1rem;
        box-shadow: 0 4px 14px rgba(23, 24, 33, 0.035);
    }
    .info-card strong {
        color: #171821 !important;
    }
    .advisor-card {
        background-color: #ffffff;
        color: #171821 !important;
        border: 1px solid #fed7aa;
        border-left: 4px solid #e86a17;
        padding: 1rem 1.25rem;
        border-radius: 14px;
        margin-bottom: 0.9rem;
        box-shadow: 0 4px 14px rgba(234, 88, 12, 0.05);
    }
    .advisor-card strong {
        color: #c2410c !important;
    }
    .draft-banner {
        background: #fff7ed;
        border: 1.5px dashed #f97316;
        color: #9a3412;
        padding: 10px 16px;
        border-radius: 12px;
        font-weight: 700;
        font-size: 0.88rem;
        margin-bottom: 10px;
        text-align: center;
    }
    .footer-box {
        text-align: center;
        padding: 1.4rem;
        margin-top: 2.8rem;
        border-top: 1px solid #ece2d8;
        color: #57534e;
        font-size: 0.88rem;
    }
    .footer-box a {
        color: #4c4975;
        font-weight: 700;
        text-decoration: none;
        margin: 0 12px;
        transition: color 0.15s ease;
    }
    .footer-box a:hover { color: #e86a17; }
    </style>
    """,
    unsafe_allow_html=True,
)


# ── Reload-Safe Draft Persistence Helpers ──
def _cleanup_old_drafts(max_age_hours: int = 24) -> None:
    """Removes expired temporary upload folders older than max_age_hours (throttled per session)."""
    if st.session_state.get("_drafts_cleaned"):
        return
    st.session_state["_drafts_cleaned"] = True
    if not DRAFT_ROOT.exists():
        return
    cutoff = time.time() - (max_age_hours * 3600)
    for child in DRAFT_ROOT.iterdir():
        try:
            if child.is_dir() and child.stat().st_mtime < cutoff:
                shutil.rmtree(child, ignore_errors=True)
        except Exception:
            pass


def _get_draft_dir(draft_id: str) -> Path:
    safe_id = re.sub(r"[^a-zA-Z0-9_-]", "", draft_id) or uuid.uuid4().hex[:12]
    d_dir = DRAFT_ROOT / safe_id
    d_dir.mkdir(parents=True, exist_ok=True)
    return d_dir


def _save_draft_excel(draft_dir: Path, name: str, data: bytes) -> None:
    (draft_dir / "feedback.xlsx").write_bytes(data)
    (draft_dir / "feedback_meta.json").write_text(json.dumps({"name": name}), encoding="utf-8")


def _load_draft_excel(draft_dir: Path) -> tuple[bytes | None, str]:
    f_path = draft_dir / "feedback.xlsx"
    m_path = draft_dir / "feedback_meta.json"
    if f_path.exists():
        name = "school_feedback.xlsx"
        if m_path.exists():
            try:
                name = json.loads(m_path.read_text(encoding="utf-8")).get("name", name)
            except Exception:
                pass
        return f_path.read_bytes(), name
    return None, ""


def _save_draft_logo(draft_dir: Path, name: str, mime: str, data: bytes) -> None:
    (draft_dir / "school_logo.bin").write_bytes(data)
    (draft_dir / "school_logo_meta.json").write_text(
        json.dumps({"name": name, "mime": mime}), encoding="utf-8"
    )


def _load_draft_logo(draft_dir: Path) -> tuple[bytes | None, str, str]:
    f_path = draft_dir / "school_logo.bin"
    m_path = draft_dir / "school_logo_meta.json"
    if f_path.exists():
        name, mime = "school_logo.png", "image/png"
        if m_path.exists():
            try:
                meta = json.loads(m_path.read_text(encoding="utf-8"))
                name = meta.get("name", name)
                mime = meta.get("mime", mime)
            except Exception:
                pass
        return f_path.read_bytes(), name, mime
    return None, "", "image/png"


def _save_draft_grade_photos(draft_dir: Path, grade: str, files: list) -> None:
    g_dir = draft_dir / "photos" / grade
    if g_dir.exists():
        shutil.rmtree(g_dir, ignore_errors=True)
    g_dir.mkdir(parents=True, exist_ok=True)
    for idx, f_obj in enumerate(files):
        safe_fname = re.sub(r"[^a-zA-Z0-9._-]", "_", f_obj.name)
        (g_dir / f"{idx:02d}_{safe_fname}").write_bytes(f_obj.getvalue())


def _load_draft_grade_photos(draft_dir: Path, grade: str) -> list[dict[str, Any]]:
    g_dir = draft_dir / "photos" / grade
    if not g_dir.exists():
        return []
    items: list[dict[str, Any]] = []
    for p in sorted(g_dir.iterdir()):
        if p.is_file():
            orig_name = re.sub(r"^\d{2}_", "", p.name)
            items.append({"name": orig_name, "bytes": p.read_bytes()})
    return items


def render_html_to_pdf(html_path: Path, pdf_path: Path) -> bool:
    """Renders HTML to A3 Landscape PDF using Chromium (Linux Cloud) or Edge/Chrome (Windows)."""
    html_txt = html_path.read_text(encoding="utf-8")
    html_txt = re.sub(r"<link[^>]+fonts\.googleapis\.com[^>]*>", "", html_txt)
    html_path.write_text(html_txt, encoding="utf-8")

    browsers = [
        "chromium",
        "chromium-browser",
        "google-chrome",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    ]
    for browser in browsers:
        for headless_flag in ("--headless=new", "--headless"):
            try:
                subprocess.run(
                    [
                        browser,
                        headless_flag,
                        "--disable-gpu",
                        "--no-sandbox",
                        "--no-zygote",
                        "--disable-dev-shm-usage",
                        "--window-size=1587,1122",
                        "--force-device-scale-factor=1",
                        f"--print-to-pdf={pdf_path.resolve()}",
                        "--no-pdf-header-footer",
                        html_path.resolve().as_uri(),
                    ],
                    check=True,
                    timeout=45,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                if pdf_path.exists() and pdf_path.stat().st_size > 5000:
                    return True
            except Exception:
                continue
    return False


def render_scaled_html_preview(raw_html: str, preview_height: int = 820) -> None:
    """
    Renders the exact A3 landscape report HTML (1587x1122) scaled cleanly to fit
    the Streamlit container width with zero right-side clipping.
    """
    preview_override = """
    <style>
      html, body {
        width: 1587px !important;
        height: 1122px !important;
        margin: 0 !important;
        padding: 0 !important;
        overflow: hidden !important;
      }
      table.report-canvas, table.page {
        width: 1587px !important;
        max-width: 1587px !important;
        height: 1122px !important;
      }
    </style>
    """
    if "</head>" in raw_html:
        doc_for_preview = raw_html.replace("</head>", f"{preview_override}</head>", 1)
    else:
        doc_for_preview = preview_override + raw_html

    scaled_wrapper = f"""
    <!DOCTYPE html>
    <html>
    <head>
    <meta charset="UTF-8">
    <style>
      * {{ box-sizing: border-box; }}
      html, body {{
        margin: 0;
        padding: 12px;
        background: #171821;
        border-radius: 16px;
        width: 100%;
        overflow-x: auto;
        overflow-y: hidden;
      }}
      #preview-outer {{
        margin: 0 auto;
        overflow: hidden;
        box-shadow: 0 14px 36px rgba(0, 0, 0, 0.45);
        border-radius: 8px;
        background: #ffffff;
      }}
      #preview-stage {{
        width: 1587px;
        height: 1122px;
        transform-origin: top left;
      }}
      #preview-frame {{
        width: 1587px;
        height: 1122px;
        border: none;
        display: block;
      }}
    </style>
    </head>
    <body>
      <div id="preview-outer">
        <div id="preview-stage">
          <iframe id="preview-frame" scrolling="no"></iframe>
        </div>
      </div>
      <script>
        const rawDoc = {doc_for_preview!r};
        const iframe = document.getElementById("preview-frame");
        iframe.srcdoc = rawDoc;

        function fitPreview() {{
          const outer = document.getElementById("preview-outer");
          const stage = document.getElementById("preview-stage");
          const availW = Math.max(320, document.documentElement.clientWidth - 24);
          const scale = Math.min(1, availW / 1587);
          const scaledW = Math.floor(1587 * scale);
          const scaledH = Math.floor(1122 * scale);

          outer.style.width = scaledW + "px";
          outer.style.height = scaledH + "px";
          stage.style.transform = "scale(" + scale + ")";
          document.body.style.height = (scaledH + 24) + "px";
        }}
        window.addEventListener("resize", fitPreview);
        fitPreview();
      </script>
    </body>
    </html>
    """
    components.html(scaled_wrapper, height=preview_height, scrolling=False)


@st.cache_data(show_spinner=False)
def inspect_excel_workbook(excel_bytes: bytes) -> tuple[list[str], list[str], list[str]]:
    """
    Cached inspection of Feedback & grade tabs across reruns when widget values change.
    Returns (detected_canonical_grades, blocking_errors, auto_fix_notes).
    """
    detected: set[str] = set()
    errors: list[str] = []
    auto_fixes: list[str] = []

    xl = pd.ExcelFile(io.BytesIO(excel_bytes))
    sheet_names = [str(s) for s in xl.sheet_names]

    resolved_fb = find_feedback_sheet_name(xl, "Feedback")
    if resolved_fb is None:
        errors.append(
            "Could not find a session log tab (expected **`Feedback`** or a tab containing `Date` and `Class` columns)."
        )
    elif resolved_fb != "Feedback":
        auto_fixes.append(f"Session log tab **`{resolved_fb}`** → **`Feedback`**")

    for raw_name in sheet_names:
        if resolved_fb and raw_name == resolved_fb:
            continue

        canon_grade = normalize_grade_label(raw_name)
        if canon_grade:
            raw_df = pd.read_excel(xl, sheet_name=raw_name, header=None)
            if len(raw_df) > 2 and raw_df.iloc[2:, 1:3].dropna(how="all").shape[0] > 0:
                detected.add(canon_grade)
                if raw_name.strip() != canon_grade:
                    auto_fixes.append(f"Tab **`{raw_name}`** → **`{canon_grade}`**")

    if resolved_fb is not None:
        df_fb = pd.read_excel(xl, sheet_name=resolved_fb)
        df_fb.columns = [str(c).strip() for c in df_fb.columns]
        class_col = next((c for c in ("Class", "Grade", "CLASS", "GRADE") if c in df_fb.columns), None)
        if class_col is None:
            errors.append(
                f"The **`{resolved_fb}`** sheet is missing a **`Class`** (or **`Grade`**) column."
            )
        else:
            unrecognized_vals: set[str] = set()
            mapped_vals: set[str] = set()
            for val in df_fb[class_col].dropna().unique():
                raw_val = str(val).strip()
                if not raw_val or raw_val.lower() == "nan":
                    continue
                canon_val = normalize_grade_label(raw_val)
                if canon_val:
                    detected.add(canon_val)
                    if raw_val.upper() != canon_val:
                        mapped_vals.add(f"`{raw_val}` → `{canon_val}`")
                else:
                    unrecognized_vals.add(f"`{raw_val}`")

            if mapped_vals:
                auto_fixes.append(
                    f"`{class_col}` values auto-mapped: " + ", ".join(sorted(mapped_vals))
                )
            if unrecognized_vals:
                errors.append(
                    f"Unrecognized grade value(s) in **`{resolved_fb}`** (`{class_col}` column): "
                    + ", ".join(sorted(unrecognized_vals))
                    + ". Valid grades are **`I`–`X`** (or pre-primary labels like `Nursery`, `LKG`, `UKG`, `Mont1`–`Mont3`, `PP1`–`PP2`)."
                )

    if not detected and not errors:
        errors.append(
            "No valid grade sheets or grade entries (`I`–`X` or pre-primary) with lesson data were found in your workbook."
        )

    return sorted(detected, key=lambda g: ROMAN_GRADES.index(g)), errors, auto_fixes


def _extract_all_dates_from_series(date_series: pd.Series) -> pd.Series:
    """Extracts single dates as well as start dates from 'From - To' holiday ranges."""
    dates: list[pd.Timestamp] = []
    for val in date_series.dropna():
        rng = parse_date_range(val)
        if rng is not None:
            dates.append(rng[0])
        else:
            ts = parse_flexible_date(val)
            if pd.notna(ts):
                dates.append(ts)
    return pd.Series(dates)


@st.cache_data(show_spinner=False)
def detect_academic_year_start_month(excel_bytes: bytes | None) -> tuple[int, str]:
    """
    Cached Academic Year start-month detection (March–August window).
    Ignores late-year dates (Sep–Feb) so a stray December entry never shifts the
    Academic Year window to Dec–Nov. Defaults to 4 (April) if none exist.
    """
    candidate_dates: list[datetime.date] = []

    if excel_bytes is not None:
        try:
            xl = pd.ExcelFile(io.BytesIO(excel_bytes))
            resolved_fb = find_feedback_sheet_name(xl, "Feedback")
            if resolved_fb is not None:
                df_fb = pd.read_excel(xl, sheet_name=resolved_fb)
                df_fb.columns = [str(c).strip() for c in df_fb.columns]
                if "Date" in df_fb.columns:
                    parsed = _extract_all_dates_from_series(df_fb["Date"])
                    if not parsed.empty:
                        candidate_dates.extend(d.date() for d in parsed.dropna())

            if not candidate_dates:
                for sheet in xl.sheet_names:
                    if resolved_fb and str(sheet) == resolved_fb:
                        continue
                    if normalize_grade_label(sheet):
                        raw_df = pd.read_excel(xl, sheet_name=sheet, header=None)
                        for val in raw_df.iloc[2:, 3:].values.flatten():
                            if pd.notna(val):
                                match = DONE_PATTERN.search(str(val))
                                if match:
                                    ts = parse_flexible_date(match.group(1))
                                    if pd.notna(ts):
                                        candidate_dates.append(ts.date())
        except Exception:
            pass

    valid_ay_starts = [d for d in candidate_dates if 3 <= d.month <= 8]
    if valid_ay_starts:
        earliest_dt = min(valid_ay_starts)
        start_m = earliest_dt.month
        month_name = earliest_dt.strftime("%B")
        return (
            start_m,
            f"{month_name} ({start_m}) — auto-detected from earliest workbook date ({earliest_dt.strftime('%d/%m/%Y')})",
        )

    return 4, "April (4) — default"


@st.cache_data(show_spinner=False)
def validate_academic_year_match(
    academic_year: str,
    start_month: int,
    date_from: datetime.date,
    date_to: datetime.date,
    excel_bytes: bytes | None = None,
) -> list[str]:
    """
    Cached verification that Report Start/End dates and uploaded Excel dates match
    the selected Academic Year.
    """
    errors: list[str] = []
    try:
        start_year = int(academic_year.split("-")[0])
    except (ValueError, IndexError):
        return errors

    ay_start = datetime.date(start_year, start_month, 1)
    end_year = start_year + 1 if start_month > 1 else start_year
    end_month = start_month - 1 if start_month > 1 else 12
    if end_month == 12:
        ay_end = datetime.date(end_year, 12, 31)
    else:
        ay_end = datetime.date(end_year, end_month + 1, 1) - datetime.timedelta(days=1)

    if not (ay_start <= date_from <= ay_end and ay_start <= date_to <= ay_end):
        errors.append(
            f"**Report Date Mismatch:** You selected Academic Year **{academic_year}** "
            f"({ay_start.strftime('%d/%m/%Y')} to {ay_end.strftime('%d/%m/%Y')}), "
            f"but your Report Dates are **{date_from.strftime('%d/%m/%Y')}** to **{date_to.strftime('%d/%m/%Y')}**."
        )

    if excel_bytes is not None:
        try:
            xl = pd.ExcelFile(io.BytesIO(excel_bytes))
            resolved_fb = find_feedback_sheet_name(xl, "Feedback")
            if resolved_fb is not None:
                df_fb = pd.read_excel(xl, sheet_name=resolved_fb)
                df_fb.columns = [str(c).strip() for c in df_fb.columns]
                if "Date" in df_fb.columns:
                    parsed_dates = _extract_all_dates_from_series(df_fb["Date"])
                    if not parsed_dates.empty:
                        in_ay = parsed_dates[
                            (parsed_dates.dt.date >= ay_start) & (parsed_dates.dt.date <= ay_end)
                        ]
                        if in_ay.empty:
                            min_d = parsed_dates.min().strftime("%d/%m/%Y")
                            max_d = parsed_dates.max().strftime("%d/%m/%Y")
                            sample_dt = parsed_dates.min().date()
                            inferred_start_yr = (
                                sample_dt.year if sample_dt.month >= start_month else sample_dt.year - 1
                            )
                            inferred_ay = f"{inferred_start_yr}-{str(inferred_start_yr + 1)[-2:]}"
                            errors.append(
                                f"**Excel Academic Year Mismatch:** You selected Academic Year **{academic_year}**, "
                                f"but the uploaded `{resolved_fb}` sheet only contains dates from **{min_d}** to **{max_d}** "
                                f"(which belongs to Academic Year **{inferred_ay}**). Please select **{inferred_ay}** "
                                f"or upload the **{academic_year}** Excel sheet."
                            )
        except Exception:
            pass

    return errors


@st.cache_data(show_spinner=False)
def prepare_live_workbook_datasets(excel_bytes: bytes) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Parses the uploaded Excel workbook into two clean, filter-ready DataFrames
    for the Live Interactive Analytics tab:
      1. sessions_df: all valid Feedback rows with parsed Date, Grade, Section,
         Conducted status (1/0), Module, Sub Module, Activity Performed.
      2. curriculum_df: all planned lessons from Grade tabs (I–X / PRE-K) with
         per-section Done-DD/MM/YYYY completion dates.
    """
    xl = pd.ExcelFile(io.BytesIO(excel_bytes))
    resolved_fb = find_feedback_sheet_name(xl, "Feedback")

    sessions_rows: list[dict[str, Any]] = []
    if resolved_fb is not None:
        df_fb = pd.read_excel(xl, sheet_name=resolved_fb)
        df_fb.columns = [str(c).strip() for c in df_fb.columns]

        date_col = next((c for c in df_fb.columns if c.lower() == "date"), None)
        class_col = next((c for c in df_fb.columns if c.lower() in ("class", "grade")), None)
        sec_col = next((c for c in df_fb.columns if c.lower() == "section"), None)
        cond_col = next((c for c in df_fb.columns if "conducted" in c.lower()), None)
        mod_col = next((c for c in df_fb.columns if c.lower() == "module"), None)
        sub_col = next((c for c in df_fb.columns if c.lower().replace("-", " ") in ("sub module", "sub domain", "subdomain")), None)
        act_col = next((c for c in df_fb.columns if "activity" in c.lower() or "topic" in c.lower()), None)

        if date_col and class_col:
            for _, r in df_fb.iterrows():
                ts = parse_flexible_date(r.get(date_col))
                if pd.isna(ts):
                    continue
                grade = normalize_grade_label(r.get(class_col))
                if not grade:
                    continue

                raw_cond = r.get(cond_col) if cond_col else None
                cond_val: int | None = None
                if pd.notna(raw_cond):
                    s_cond = str(raw_cond).strip().lower()
                    if s_cond in ("1", "1.0", "yes", "y", "true", "1=yes"):
                        cond_val = 1
                    elif s_cond in ("0", "0.0", "no", "n", "false", "0=no"):
                        cond_val = 0

                if cond_val is None:
                    continue

                sec_val = str(r.get(sec_col, "")).strip() if sec_col and pd.notna(r.get(sec_col)) else "—"
                if not sec_val or sec_val.lower() == "nan":
                    sec_val = "—"

                mod_val = str(r.get(mod_col, "")).strip() if mod_col and pd.notna(r.get(mod_col)) else ""
                if mod_val.lower() == "nan":
                    mod_val = ""
                sub_val = str(r.get(sub_col, "")).strip() if sub_col and pd.notna(r.get(sub_col)) else ""
                if sub_val.lower() == "nan":
                    sub_val = ""
                act_val = str(r.get(act_col, "")).strip() if act_col and pd.notna(r.get(act_col)) else ""
                if act_val.lower() == "nan":
                    act_val = ""

                sessions_rows.append({
                    "Date": ts.date(),
                    "Month": ts.strftime("%Y-%m"),
                    "Month_Label": ts.strftime("%b %Y"),
                    "Grade": grade,
                    "Section": sec_val,
                    "Conducted": cond_val,
                    "Status": "Conducted" if cond_val == 1 else "No-Show",
                    "Module": mod_val or "Unspecified",
                    "Sub_Module": sub_val,
                    "Activity": act_val,
                    "Activity_Key": act_val.lower(),
                })

    sessions_df = pd.DataFrame(sessions_rows)

    curriculum_rows: list[dict[str, Any]] = []
    for raw_name in xl.sheet_names:
        if resolved_fb and str(raw_name) == resolved_fb:
            continue
        grade = normalize_grade_label(raw_name)
        if not grade:
            continue
        raw_df = pd.read_excel(xl, sheet_name=raw_name, header=None)
        if len(raw_df) <= 2:
            continue

        sec_headers: dict[int, str] = {}
        for c_idx in range(3, len(raw_df.columns)):
            h_val = raw_df.iloc[1, c_idx]
            sec_headers[c_idx] = str(h_val).strip() if pd.notna(h_val) and str(h_val).strip() else f"Sec {c_idx - 2}"

        body = raw_df.iloc[2:].copy()
        body.iloc[:, 0] = body.iloc[:, 0].ffill()
        body.iloc[:, 1] = body.iloc[:, 1].ffill()

        for _, r in body.iterrows():
            mod_s = str(r.iloc[0]).strip() if pd.notna(r.iloc[0]) else ""
            sub_s = str(r.iloc[1]).strip() if len(r) > 1 and pd.notna(r.iloc[1]) else ""
            les_s = str(r.iloc[2]).strip() if len(r) > 2 and pd.notna(r.iloc[2]) else ""
            if not sub_s and not les_s:
                continue

            sec_dates: dict[str, datetime.date] = {}
            for c_idx, sec_name in sec_headers.items():
                cell_v = r.iloc[c_idx] if c_idx < len(r) else None
                if pd.notna(cell_v):
                    m = DONE_PATTERN.search(str(cell_v).strip())
                    if m:
                        dt_parsed = parse_flexible_date(m.group(1).strip())
                        if pd.notna(dt_parsed):
                            sec_dates[sec_name] = dt_parsed.date()

            curriculum_rows.append({
                "Grade": grade,
                "Module": mod_s or "Unspecified",
                "Sub_Module": sub_s,
                "Lesson_Plan": les_s or sub_s,
                "Section_Dates": sec_dates,
                "Earliest_Done": min(sec_dates.values()) if sec_dates else None,
            })

    curriculum_df = pd.DataFrame(curriculum_rows)
    return sessions_df, curriculum_df


@st.cache_data(show_spinner=False)
def build_sample_excel_bytes() -> bytes:
    """Generates and caches a clean sample Excel template with strict DD/MM/YYYY date validation."""
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        fb_sample = pd.DataFrame([
            {
                "Date": datetime.date(2026, 10, 15),
                "Class": "III",
                "Section": "A",
                "Time": "10:00 - 10:45",
                "Class Conducted (1=YES, 0=NO)": 1,
                "Number of Students": 32,
                "Module": "Conceptual",
                "Sub Module": "Science",
                "Activity Performed": "Water Cycle",
                "Positive Feedback and Comments": "Students actively built the model.",
                "Negative Feedback and Comments": "",
            },
            {
                "Date": datetime.date(2026, 10, 16),
                "Class": "IV",
                "Section": "B",
                "Time": "11:00 - 11:45",
                "Class Conducted (1=YES, 0=NO)": 0,
                "Number of Students": 0,
                "Module": "Robotics & Engineering",
                "Sub Module": "Mechatronics",
                "Activity Performed": "Music LEDs",
                "Positive Feedback and Comments": "No show due to school assembly",
                "Negative Feedback and Comments": "",
            },
        ])
        fb_sample.to_excel(writer, sheet_name="Feedback", index=False)

        ws_fb = writer.sheets["Feedback"]
        for row_idx in range(2, 1001):
            ws_fb[f"A{row_idx}"].number_format = "DD/MM/YYYY"

        dv_date = DataValidation(
            type="date",
            operator="between",
            formula1=datetime.date(2024, 1, 1),
            formula2=datetime.date(2035, 12, 31),
            allow_blank=True,
        )
        dv_date.errorStyle = "stop"
        dv_date.errorTitle = "Invalid Date Format"
        dv_date.error = "Please enter a valid date in DD/MM/YYYY format (for example: 15/10/2026)."
        dv_date.promptTitle = "Session Date (DD/MM/YYYY)"
        dv_date.prompt = "Enter the session date as DD/MM/YYYY (e.g., 15/10/2026)."
        ws_fb.add_data_validation(dv_date)
        dv_date.add("A2:A1000")

        for g in ["III", "IV"]:
            grade_df = pd.DataFrame([
                ["", "", "", "Delivery Status by Section", ""],
                ["Module", "Sub Module", "Lesson Plan", "A", "B"],
                ["Conceptual", "Science", "Water Cycle", "Done-15/10/2026", ""],
                ["Robotics & Engineering", "Mechatronics", "Music LEDs", "", ""],
            ])
            grade_df.to_excel(writer, sheet_name=g, index=False, header=False)
    return buf.getvalue()


def _strip_md(text: str) -> str:
    """Removes Markdown bold/code markers so exported Excel cells are clean plain text."""
    return re.sub(r"[`*]+", "", str(text)).strip()


def _parse_structured_errors(
    invalid_details: list[str],
    grade_sheet_errs: list[str],
    single_row_alerts: list[str],
    spelling_errs: list[str],
) -> list[dict[str, str]]:
    """Converts Gate 1A–1D error strings into clean tabular rows for Excel export & on-screen preview."""
    rows: list[dict[str, str]] = []

    for item in invalid_details:
        clean = _strip_md(item)
        m = re.match(r"^(.+?)\s*Sheet\s*→\s*Row\s*(\d+)\s*\((.+)\)$", clean)
        if m:
            rows.append({
                "Error Category": "Invalid Session Date",
                "Tab / Sheet": m.group(1).strip(),
                "Row": m.group(2).strip(),
                "Column / Field": "Date",
                "Current Value": m.group(3).strip(),
                "How to Fix": "Enter a valid calendar date in DD/MM/YYYY format.",
            })
        else:
            rows.append({
                "Error Category": "Invalid Session Date",
                "Tab / Sheet": "Feedback",
                "Row": "—",
                "Column / Field": "Date",
                "Current Value": clean,
                "How to Fix": "Enter a valid calendar date in DD/MM/YYYY format.",
            })

    for item in grade_sheet_errs:
        clean = _strip_md(item)
        m = re.match(
            r"^Grade Tab\s+(.+?)\s*→\s*Row\s*(\d+),\s*Col\s*([A-Z]+)\s*\(Section\s*(.+?)\)\s*\[Lesson:\s*(.+?)\]:\s*found\s*(.+?)\s*—\s*(.+)$",
            clean,
        )
        if m:
            rows.append({
                "Error Category": "Invalid Grade Completion Cell",
                "Tab / Sheet": m.group(1).strip(),
                "Row": m.group(2).strip(),
                "Column / Field": f"Col {m.group(3).strip()} (Section {m.group(4).strip()})",
                "Current Value": f"{m.group(6).strip()} [Lesson: {m.group(5).strip()}]",
                "How to Fix": m.group(7).strip().capitalize(),
            })
        else:
            rows.append({
                "Error Category": "Invalid Grade Completion Cell",
                "Tab / Sheet": "Grade Tab",
                "Row": "—",
                "Column / Field": "Section",
                "Current Value": clean,
                "How to Fix": "Use Done-DD/MM/YYYY format (or leave blank if pending).",
            })

    for item in single_row_alerts:
        clean = _strip_md(item)
        m = re.match(r"^(.+?)\s*Sheet\s*→\s*Row\s*(\d+)\s*\((.+?)\):\s*(.+)$", clean)
        if m:
            rows.append({
                "Error Category": "Incomplete / Summary Row",
                "Tab / Sheet": m.group(1).strip(),
                "Row": m.group(2).strip(),
                "Column / Field": "Class / Section / Time",
                "Current Value": m.group(3).strip(),
                "How to Fix": m.group(4).strip(),
            })
        else:
            rows.append({
                "Error Category": "Incomplete / Summary Row",
                "Tab / Sheet": "Feedback",
                "Row": "—",
                "Column / Field": "Class / Section / Time",
                "Current Value": clean,
                "How to Fix": "List each scheduled session with Class and Class Conducted = 0.",
            })

    for item in spelling_errs:
        clean = _strip_md(item)
        m = re.match(
            r"^(.+?)\s*→\s*Row\s*(\d+)\s*\((.+?)\):\s*found\s*(.+?)(?:\s*—\s*(Did you mean.+))?$",
            clean,
        )
        if m:
            tab_lbl = m.group(1).replace("Sheet", "").replace("Grade Tab", "").strip()
            rows.append({
                "Error Category": "Curriculum Spelling Mismatch",
                "Tab / Sheet": tab_lbl,
                "Row": m.group(2).strip(),
                "Column / Field": m.group(3).strip(),
                "Current Value": m.group(4).strip(),
                "How to Fix": m.group(5).strip() if m.group(5) else "Match exact name in Valid_Curriculum_Reference tab.",
            })
        else:
            rows.append({
                "Error Category": "Curriculum Spelling Mismatch",
                "Tab / Sheet": "—",
                "Row": "—",
                "Column / Field": "Module / Sub Module",
                "Current Value": clean,
                "How to Fix": "Match exact name in Valid_Curriculum_Reference tab.",
            })

    return rows


def build_validation_errors_excel(
    error_rows: list[dict[str, str]],
    master_catalog: dict | None = None,
) -> bytes:
    """Builds a multi-tab Excel checklist of all workbook errors + official curriculum reference names."""
    buf = io.BytesIO()
    df_errs = pd.DataFrame(error_rows)

    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df_errs.to_excel(writer, sheet_name="Errors_To_Fix", index=False)
        ws = writer.sheets["Errors_To_Fix"]

        header_fill = PatternFill(start_color="171821", end_color="171821", fill_type="solid")
        header_font = Font(color="FFFFFF", bold=True)
        for col_idx in range(1, len(df_errs.columns) + 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)

        col_widths = {"A": 28, "B": 16, "C": 10, "D": 24, "E": 34, "F": 54}
        for col_letter, width in col_widths.items():
            ws.column_dimensions[col_letter].width = width

        for row_idx in range(2, len(df_errs) + 2):
            for col_idx in range(1, len(df_errs.columns) + 1):
                ws.cell(row=row_idx, column=col_idx).alignment = Alignment(
                    horizontal="left", vertical="top", wrap_text=True
                )

        if master_catalog and master_catalog.get("loaded"):
            mods = sorted(master_catalog.get("modules", {}).values())
            subs = sorted(master_catalog.get("sub_modules", {}).values())
            max_len = max(len(mods), len(subs), 1)
            combined_ref = [
                {
                    "Valid Module": mods[i] if i < len(mods) else "",
                    "Valid Sub Module": subs[i] if i < len(subs) else "",
                }
                for i in range(max_len)
            ]
            df_ref = pd.DataFrame(combined_ref)
            df_ref.to_excel(writer, sheet_name="Valid_Curriculum_Reference", index=False)
            ws_ref = writer.sheets["Valid_Curriculum_Reference"]
            for col_idx in range(1, 3):
                c = ws_ref.cell(row=1, column=col_idx)
                c.fill = header_fill
                c.font = header_font
            ws_ref.column_dimensions["A"].width = 28
            ws_ref.column_dimensions["B"].width = 32

    return buf.getvalue()


def render_kpi_help_guide(expanded: bool = False) -> None:
    """
    Renders an interactive, mobile-friendly KPI & Chart Calculation Reference
    with native Streamlit '?' help tooltips so educators can verify every number.
    """
    with st.expander("❓ How Every KPI Card & Chart Is Calculated (Tap '?' Icons or Expand for Details)", expanded=expanded):
        st.caption(
            "Hover over or tap any **(?)** icon beside a metric below for a quick definition, "
            "or check the formula table for exact sheet sources."
        )

        g_tab1, g_tab2, g_tab3 = st.tabs([
            "📅 Monthly View KPIs (5 Cards)",
            "📈 Academic Year View KPIs (4 Cards)",
            "📊 Dashboard Charts (4 Graphs)",
        ])

        with g_tab1:
            m1, m2, m3, m4, m5 = st.columns(5)
            m1.metric(
                "Grades Covered",
                "Feedback",
                delta="Source: Feedback tab",
                delta_color="off",
                help="Count of distinct active grades (e.g., III–IX) with at least one conducted session (Class Conducted = 1) during the selected reporting month.",
            )
            m2.metric(
                "Monthly Activities",
                "Feedback",
                delta="Source: Feedback tab",
                delta_color="off",
                help="Count of unique (Grade, Activity Performed) pairs delivered in the selected month where Class Conducted = 1 and Sub Module is filled. Teaching the same activity to Sections A, B, and C counts as 1 unique activity for that grade.",
            )
            m3.metric(
                "Monthly Sessions",
                "Feedback",
                delta="Source: Feedback tab",
                delta_color="off",
                help="Total number of conducted class rows (Class Conducted = 1) in the Feedback tab during the selected reporting month. Every conducted row counts as 1 session.",
            )
            m4.metric(
                "Monthly No-Shows",
                "Feedback",
                delta="Source: Feedback tab",
                delta_color="off",
                help="Total number of scheduled class rows marked Class Conducted = 0 (cancelled due to holidays, exams, or school events) during the selected reporting month.",
            )
            m5.metric(
                "Monthly Completion %",
                "Grade Tabs",
                delta="Source: Grade tabs",
                delta_color="off",
                help="Formula: (Lessons whose majority of sections have Done-DD/MM/YYYY in this reporting month ÷ Total planned lessons across all Grade tabs for the full academic year) × 100.",
            )
            st.markdown(
                """
| Monthly KPI Card | Excel Tab Source | Exact Formula & Rule |
| :--- | :--- | :--- |
| **Grades Covered** | `Feedback` tab | Distinct grades with `Class Conducted = 1` between Report Start & End Dates. |
| **Monthly Activities Conducted** | `Feedback` tab | Unique `(Grade, Activity Performed)` pairs with `Class Conducted = 1` and non-empty `Sub Module` in the selected month. |
| **Monthly Sessions Delivered** | `Feedback` tab | Total rows with `Class Conducted = 1` in the selected month (each conducted row = 1 session). |
| **Monthly No-Shows** | `Feedback` tab | Total rows with `Class Conducted = 0` in the selected month (blank holiday rows without Class/Conducted=0 are tracked separately in Portal Intelligence). |
| **Monthly Completion Rate (%)** | Grade tabs (`I`–`X`) | `round((Lessons completed by majority of sections in this month ÷ Total planned lessons for the full year) × 100)`. |
                """
            )

        with g_tab2:
            y1, y2, y3, y4 = st.columns(4)
            y1.metric(
                "YTD Grades Covered",
                "Feedback",
                delta="Source: Feedback tab",
                delta_color="off",
                help="Count of distinct active grades with at least one conducted session (Class Conducted = 1) from the start of the Academic Year through the Report End Date.",
            )
            y2.metric(
                "Total Activities (YTD)",
                "Feedback",
                delta="Source: Feedback tab",
                delta_color="off",
                help="Count of unique (Grade, Activity Performed) pairs with Class Conducted = 1 and a non-empty Sub Module from the start of the Academic Year through the Report End Date.",
            )
            y3.metric(
                "Total Sessions (YTD)",
                "Feedback",
                delta="Source: Feedback tab",
                delta_color="off",
                help="Cumulative count of all rows marked Class Conducted = 1 in the Feedback tab from the start of the Academic Year through the Report End Date.",
            )
            y4.metric(
                "Overall Completion %",
                "Grade Tabs",
                delta="Source: Grade tabs",
                delta_color="off",
                help="Formula: (Lessons across all Grade tabs with at least one section marked Done-DD/MM/YYYY up to the Report End Date ÷ Total planned lessons for the full academic year) × 100.",
            )
            st.markdown(
                """
| Academic Year KPI Card | Excel Tab Source | Exact Formula & Rule |
| :--- | :--- | :--- |
| **Grades Covered (YTD)** | `Feedback` tab | Distinct grades with `Class Conducted = 1` from Academic Year start through Report End Date. |
| **Total Activities Conducted** | `Feedback` tab | Unique `(Grade, Activity Performed)` pairs with `Class Conducted = 1` and non-empty `Sub Module` from Academic Year start through Report End Date. |
| **Total Sessions Delivered** | `Feedback` tab | Total rows with `Class Conducted = 1` from Academic Year start through Report End Date. |
| **Overall Completion Rate (%)** | Grade tabs (`I`–`X`) | `round((Lessons with ≥1 section marked Done on or before Report End Date ÷ Total planned lessons for the full year) × 100)`. |
                """
            )

        with g_tab3:
            st.markdown(
                """
| Dashboard Chart | Excel Tab Source | How Each Bar / Line / Slice Is Calculated |
| :--- | :--- | :--- |
| **1. Activities Conducted Per Grade** *(Grouped Bar Chart)* | `Feedback` + Grade tabs | • **Monthly (Bright Bar):** Unique `(Grade, Activity)` in `Feedback` for the selected month.<br>• **Cumulative (Darker Bar):** Unique `(Grade, Activity)` in `Feedback` from Academic Year start through Report End Date.<br>• **Planned (Grey Bar):** Total lesson rows (Row 3 onward) listed in that Grade's curriculum tab. |
| **2. Session Completion Trend** *(Line Chart)* | `Feedback` tab | • **Monthly Sessions (Orange Line):** Count of `Class Conducted = 1` rows in each calendar month.<br>• **YTD Cumulative Sessions (Blue Line):** Running cumulative sum of `Class Conducted = 1` rows from the start of the Academic Year. |
| **3. Sub Module Distribution** *(Donut Chart)* | `Feedback` tab | Share of **Monthly Activities Conducted** (`Class Conducted = 1`, unique per grade) grouped by `Sub Module` (top 7 shown individually; remaining grouped into `Others`). |
| **4. Module Distribution** *(Stacked Bar Chart)* | `Feedback` tab | Breakdown of **Monthly Activities Conducted** per grade across `Conceptual`, `Robotics & Engineering`, `Technology`, and `Life Skills`. |
                """
            )


# ── Initialize Draft Session ID (Persisted in URL Query Params Across Reloads) ──
_cleanup_old_drafts(max_age_hours=24)
qp = st.query_params
draft_id = qp.get("draft", "")
if not draft_id:
    draft_id = uuid.uuid4().hex[:12]
draft_dir = _get_draft_dir(draft_id)

# ── Top CognoQuest-Style Studio Navbar (Official Light-BG Logo Left + Charcoal Account Pill Right) ──
ui_logo_uri = _get_ui_logo_data_uri()
nav_left, nav_right = st.columns([4.1, 1.9], vertical_alignment="center")

with nav_left:
    if ui_logo_uri:
        st.markdown(
            f'<a href="https://cognospace.in" target="_blank" title="Visit CognoSpace Official Website" '
            f'style="display:inline-flex; align-items:center; text-decoration:none;">'
            f'<img src="{ui_logo_uri}" alt="CognoSpace Experiential Learning" style="height:50px; width:auto; display:block;" />'
            f'</a>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            '<div style="font-size:1.35rem; font-weight:800; color:#171821;"><span style="color:#e86a17;">✦</span> CognoSpace <span style="font-size:0.82rem; font-weight:600; color:#78716c;">Experiential Learning</span></div>',
            unsafe_allow_html=True,
        )

with nav_right:
    if "auth" in st.secrets:
        initials = "".join(part[0] for part in current_user["name"].split()[:2]).upper() or "CS"
        first_name = current_user["name"].split()[0] if current_user["name"].split() else "Educator"
        avatar_html = (
            f'<img src="{current_user["picture"]}" alt="{initials}" '
            f'style="width:40px; height:40px; border-radius:50%; object-fit:cover; border:2px solid #e86a17; flex-shrink:0;" />'
            if current_user.get("picture")
            else f"""<div style="width:40px; height:40px; border-radius:50%;
                        background:linear-gradient(135deg, #171821, #4c4975);
                        color:#ff9a56; font-weight:800; font-size:0.95rem;
                        display:flex; align-items:center; justify-content:center;
                        border:2px solid #e86a17; flex-shrink:0;">{initials}</div>"""
        )
        with st.popover(f"🟢 {first_name}  ·  Educator  →", use_container_width=True):
            st.markdown(
                f"""
                <div style="padding:4px 2px 10px 2px; border-bottom:1px solid #efe4d8; margin-bottom:10px;">
                    <div style="display:flex; align-items:center; gap:10px;">
                        {avatar_html}
                        <div style="overflow:hidden;">
                            <div style="font-weight:700; color:#171821; font-size:0.92rem; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">
                                {current_user['name']}
                            </div>
                            <div style="color:#57534e; font-size:0.78rem; font-family:monospace;">
                                {current_user['email']}
                            </div>
                        </div>
                    </div>
                    <div style="margin-top:8px; display:inline-block; background:#ecfdf5; color:#15803d;
                                border:1px solid #bbf7d0; border-radius:999px; padding:2px 10px;
                                font-size:0.72rem; font-weight:700;">
                        ✓ Authorized CognoSpace Educator
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.button(
                "Sign Out of Studio",
                icon=":material/logout:",
                on_click=st.logout,
                type="primary",
                use_container_width=True,
            )
    else:
        st.markdown(
            '<div style="text-align:right;"><span style="display:inline-flex; align-items:center; gap:8px; background:#171821; color:#ffffff; padding:8px 18px; border-radius:999px; font-size:0.82rem; font-weight:700; box-shadow:0 4px 12px rgba(23,24,33,0.12);">✦ Educator Studio  →</span></div>',
            unsafe_allow_html=True,
        )

# ── Animated CognoQuest-Inspired Studio Hero Banner (Live Session State Aware) ──
hero_school_lbl = (
    st.session_state.get("generated_report", {}).get("school_name")
    or qp.get("school", "")
).strip()

if "generated_report" in st.session_state:
    rep_meta = st.session_state["generated_report"]
    hero_stage_idx = 2
    hero_status_msg = (
        f"Stage 03 Active · {rep_meta['report_month']} {rep_meta['academic_year']} A3 Executive PDF preview ready!"
    )
elif "validation_report" in st.session_state:
    v_meta = st.session_state["validation_report"]
    hero_stage_idx = 0
    hero_status_msg = (
        f"Stage 01 Alert · {v_meta['total_errors']} workbook item(s) flagged — download checklist below"
    )
elif (draft_dir / "feedback.xlsx").exists():
    hero_stage_idx = 1
    hero_status_msg = (
        "Stage 02 Unlocked · Saved workbook detected — explore Live Interactive Analytics anytime"
    )
else:
    hero_stage_idx = -1
    hero_status_msg = ""

render_animated_studio_hero(
    school_name=hero_school_lbl,
    active_stage=hero_stage_idx,
    status_text=hero_status_msg,
    height=196,
)

# ── Main Segmented Pill Navigation Tabs ──
tab_generate, tab_live, tab_advisor, tab_guide, tab_about = st.tabs([
    "📊 Generate Monthly Report",
    "📈 Live Interactive Analytics",
    "🎯 Activity Execution Advisor",
    "📖 Educator Guide & Sample Template",
    "🏢 About CognoSpace",
])

# ══════════════════════════════════════════════════════════════
# TAB 1: REPORT GENERATOR
# ══════════════════════════════════════════════════════════════
with tab_generate:
    with st.container(border=True):
        st.markdown('<div class="step-badge">STEP 01 OF 03 · SCHOOL &amp; REPORTING PERIOD</div>', unsafe_allow_html=True)
        st.subheader("Enter School & Reporting Period Details")

        default_school = qp.get("school", "")
        default_loc = qp.get("loc", "")
        default_ay = qp.get("ay", "2026-27")

        try:
            default_from = datetime.date.fromisoformat(qp.get("from", "2026-10-01"))
        except ValueError:
            default_from = datetime.date(2026, 10, 1)

        try:
            default_to = datetime.date.fromisoformat(qp.get("to", "2026-10-31"))
        except ValueError:
            default_to = datetime.date(2026, 10, 31)

        ay_options = [f"{y}-{str(y + 1)[-2:]}" for y in range(2023, 2033)]

        r1_c1, r1_c2, r1_c3 = st.columns(3)
        with r1_c1:
            school_name = st.text_input(
                "School Name (Enter Complete Name) *",
                value=default_school,
                placeholder="e.g., Accord School",
                help="Enter the full official name of the school as it should appear on the report header.",
            )
        with r1_c2:
            ay_idx = ay_options.index(default_ay) if default_ay in ay_options else ay_options.index("2026-27")
            academic_year = st.selectbox(
                "Academic Year *",
                ay_options,
                index=ay_idx,
                help="Select the current academic session (e.g., 2026-27). Must match the dates in your Excel file.",
            )
        with r1_c3:
            school_location = st.text_input(
                "City / Location *",
                value=default_loc,
                placeholder="e.g., Tirupati",
                help="Enter the city or town where the school campus is located.",
            )

        r2_c1, r2_c2 = st.columns(2)
        with r2_c1:
            date_from = st.date_input(
                "Report Start Date *",
                value=default_from,
                format="DD/MM/YYYY",
                help="Select the first day of the reporting month (e.g., 01/10/2026). Must be in the same month as Report End Date.",
            )
        with r2_c2:
            date_to = st.date_input(
                "Report End Date *",
                value=default_to,
                format="DD/MM/YYYY",
                help="Select the last day of the same reporting month (e.g., 31/10/2026). YTD totals from the start of the academic year are calculated automatically.",
            )

    desired_qp = {
        "draft": draft_id,
        "school": school_name,
        "loc": school_location,
        "ay": academic_year,
        "from": date_from.isoformat(),
        "to": date_to.isoformat(),
    }
    if any(qp.get(k) != v for k, v in desired_qp.items()):
        st.query_params.update(desired_qp)

    with st.container(border=True):
        st.markdown('<div class="step-badge">STEP 02 OF 03 · WORKBOOK &amp; SCHOOL BRANDING</div>', unsafe_allow_html=True)
        hdr_s2_c1, hdr_s2_c2 = st.columns([4, 1])
        with hdr_s2_c1:
            st.subheader("Upload School Feedback Sheet & School Logo (Both Required)")
        with hdr_s2_c2:
            if st.button("🗑️ Clear Saved Draft", help="Clear cached Excel, Logo & Photos to start fresh for a new school", use_container_width=True):
                shutil.rmtree(draft_dir, ignore_errors=True)
                for k_clear in ("generated_report", "validation_report", "confirm_report_accuracy"):
                    st.session_state.pop(k_clear, None)
                new_draft_id = uuid.uuid4().hex[:12]
                st.query_params["draft"] = new_draft_id
                st.rerun()

        u1, u2 = st.columns(2)
        with u1:
            st.markdown(
                '<div style="font-size:14px; font-weight:600; color:#171821; margin-bottom:6px; line-height:1.6;">'
                'Upload School Feedback Excel File (.xlsx) * &nbsp;'
                '<a href="https://docs.google.com/spreadsheets/d/1YOnDowKinbzM5nH7ko-Vxn9M-ueFVyIl_dwUYRD0Cko/edit?usp=drive_link" target="_blank" '
                'style="font-size:13px; color:#e86a17; text-decoration:underline; font-weight:700;">'
                '📎 View Reference Format Sheet</a>'
                '</div>',
                unsafe_allow_html=True,
            )
            uploaded_excel = st.file_uploader(
                "Upload School Feedback Excel File (.xlsx) *",
                type=["xlsx"],
                label_visibility="collapsed",
                help="Upload your completed school_feedback.xlsx file (auto-saved across page reloads).",
            )
            if uploaded_excel is not None:
                excel_bytes_val = uploaded_excel.getvalue()
                excel_file_name = uploaded_excel.name
                _save_draft_excel(draft_dir, excel_file_name, excel_bytes_val)
            else:
                excel_bytes_val, excel_file_name = _load_draft_excel(draft_dir)
                if excel_bytes_val is not None:
                    st.caption(f"💾 **Restored Saved Excel:** `{excel_file_name}` (upload a new file above to replace)")

        with u2:
            st.markdown(
                '<div style="font-size:14px; font-weight:600; color:#171821; margin-bottom:6px; line-height:1.6;">'
                'Upload School Logo * (PNG/JPG)'
                '</div>',
                unsafe_allow_html=True,
            )
            uploaded_school_logo = st.file_uploader(
                "Upload School Logo * (PNG/JPG)",
                type=["png", "jpg", "jpeg"],
                label_visibility="collapsed",
                help="Required: Upload the official school logo (auto-saved across page reloads).",
            )
            if uploaded_school_logo is not None:
                logo_bytes_val = uploaded_school_logo.getvalue()
                logo_file_name = uploaded_school_logo.name
                logo_mime_val = uploaded_school_logo.type or "image/png"
                _save_draft_logo(draft_dir, logo_file_name, logo_mime_val, logo_bytes_val)
            else:
                logo_bytes_val, logo_file_name, logo_mime_val = _load_draft_logo(draft_dir)
                if logo_bytes_val is not None:
                    st.caption(f"💾 **Restored Saved Logo:** `{logo_file_name}` (upload a new logo above to replace)")

        academic_year_start_month, start_month_desc = detect_academic_year_start_month(excel_bytes_val)

        is_multi_month = (date_from.year != date_to.year) or (date_from.month != date_to.month)
        if date_from > date_to:
            st.error("⚠️ **Invalid Date Range:** **Report Start Date** cannot be later than **Report End Date**.")
        elif is_multi_month:
            st.error(
                f"⚠️ **Single-Month Report Only:** Your **Report Start Date** ({date_from.strftime('%d/%m/%Y')}) and "
                f"**Report End Date** ({date_to.strftime('%d/%m/%Y')}) are in different months. "
                "Because this is a monthly dashboard, both dates must be within the **same calendar month** "
                "(for example, `01/10/2026` to `31/10/2026`). Year-to-Date (YTD) totals from the start of the academic year are included automatically!"
            )

        detected_grades: list[str] = []
        excel_validation_errors: list[str] = []
        excel_auto_fixes: list[str] = []
        ay_validation_errors: list[str] = validate_academic_year_match(
            academic_year=academic_year,
            start_month=academic_year_start_month,
            date_from=date_from,
            date_to=date_to,
            excel_bytes=excel_bytes_val,
        )

        for ay_err in ay_validation_errors:
            st.error(f"⚠️ {ay_err}")

        if excel_bytes_val is not None:
            try:
                detected_grades, excel_validation_errors, excel_auto_fixes = inspect_excel_workbook(excel_bytes_val)
                if excel_validation_errors:
                    for err in excel_validation_errors:
                        st.error(f"❌ **Workbook Error:** {err}")
                elif detected_grades and not ay_validation_errors and not is_multi_month and date_from <= date_to:
                    auto_fix_msg = (
                        f"<br>✨ **Auto-Normalized:** {'; '.join(excel_auto_fixes)}"
                        if excel_auto_fixes
                        else ""
                    )
                    st.info(
                        f"📋 **Auto-Detected Grades:** {', '.join(detected_grades)} &nbsp;|&nbsp; "
                        f"📅 **Academic Year Start:** {start_month_desc}{auto_fix_msg}"
                    )
            except Exception as e:
                excel_validation_errors.append(f"Could not read Excel file: {e}")
                st.error(f"❌ Could not read sheets from Excel file: {e}")

        with st.expander("📸 Optional: Upload Grade-Wise Activity Photos (Generates Page 2 Gallery — Auto-Saved Across Reloads)"):
            resolved_grade_photos: dict[str, list[dict[str, Any]]] = {}
            if excel_bytes_val is None:
                st.caption("Upload your Excel file above first to unlock grade-wise photo uploaders.")
            elif not detected_grades:
                st.caption("Fix any workbook formatting issues above to unlock grade-wise photo uploaders.")
            else:
                st.caption(
                    "Upload up to 4 photos for each detected grade (automatically saved so browser reloads won't lose them). "
                    "If skipped, a clean 1-page executive report is generated."
                )
                photo_cols = st.columns(3)
                for idx, g in enumerate(detected_grades):
                    with photo_cols[idx % 3]:
                        new_uploads = st.file_uploader(
                            f"Grade {g} Photos",
                            type=["png", "jpg", "jpeg", "webp"],
                            accept_multiple_files=True,
                            key=f"photos_{draft_id}_{g}",
                        )
                        if new_uploads:
                            _save_draft_grade_photos(draft_dir, g, new_uploads)
                            resolved_grade_photos[g] = [
                                {"name": f.name, "bytes": f.getvalue()} for f in new_uploads
                            ]
                        else:
                            saved_photos = _load_draft_grade_photos(draft_dir, g)
                            resolved_grade_photos[g] = saved_photos
                            if saved_photos:
                                st.caption(f"💾 {len(saved_photos)} saved photo(s) retained for Grade {g}")

    with st.container(border=True):
        st.markdown('<div class="step-badge">STEP 03 OF 03 · VALIDATE, SYNC &amp; RENDER A3 PDF</div>', unsafe_allow_html=True)
        st.subheader("Launch Report Validation & Executive Preview")

        if st.button("🚀 Generate & Preview Monthly Report  →", type="primary", use_container_width=True):
            st.session_state["confirm_report_accuracy"] = False
            st.session_state.pop("validation_report", None)

            missing_fields: list[str] = []
            if not school_name or not school_name.strip():
                missing_fields.append("**School Name**")
            if not academic_year:
                missing_fields.append("**Academic Year**")
            if not school_location or not school_location.strip():
                missing_fields.append("**City / Location**")
            if not date_from:
                missing_fields.append("**Report Start Date**")
            if not date_to:
                missing_fields.append("**Report End Date**")
            if excel_bytes_val is None:
                missing_fields.append("**School Feedback Excel File (.xlsx)**")
            if logo_bytes_val is None:
                missing_fields.append("**School Logo (PNG/JPG)**")

            if missing_fields:
                st.session_state.pop("generated_report", None)
                st.error(
                    "⚠️ **Cannot Generate Report — Missing Required Details:**\n\n"
                    "Please provide the following required fields before generating:\n"
                    + "\n".join(f"- {item}" for item in missing_fields)
                )
            elif date_from > date_to:
                st.session_state.pop("generated_report", None)
                st.error("⚠️ **Invalid Date Range:** **Report Start Date** cannot be later than **Report End Date**.")
            elif is_multi_month:
                st.session_state.pop("generated_report", None)
                st.error(
                    "⚠️ **Cannot Generate Report — Multiple Months Selected:** "
                    "Please select a **Report Start Date** and **Report End Date** within the **same month** "
                    "(e.g., `01/10/2026` to `31/10/2026`). Cumulative YTD data is already calculated automatically."
                )
            elif ay_validation_errors:
                st.session_state.pop("generated_report", None)
                st.error(
                    "⚠️ **Cannot Generate Report — Academic Year Mismatch:**\n\n"
                    + "\n".join(f"- {err}" for err in ay_validation_errors)
                )
            elif excel_validation_errors:
                st.session_state.pop("generated_report", None)
                st.error(
                    "⚠️ **Cannot Generate Report — Please Fix the Workbook Errors Shown Above:**\n\n"
                    + "\n".join(f"- {err}" for err in excel_validation_errors)
                )
            elif not detected_grades:
                st.session_state.pop("generated_report", None)
                st.error("⚠️ No active grades (`I`–`X` or pre-primary) were found in your uploaded Excel workbook.")
            else:
                with st.status("Generating your STEAM report...", expanded=True) as status_box:
                    try:
                        with tempfile.TemporaryDirectory() as tmp_dir:
                            tmp_path = Path(tmp_dir)
                            excel_tmp = tmp_path / "school_feedback.xlsx"
                            excel_tmp.write_bytes(excel_bytes_val)

                            config = {
                                "school_name": school_name.strip(),
                                "school_location": school_location.strip(),
                                "academic_year": academic_year,
                                "company_name": "CognoSpace Experiential Learning",
                                "report_subtitle": "Experiential Learning Progress Across All Grades",
                                "excel_file": str(excel_tmp),
                                "feedback_sheet": "Feedback",
                                "grade_sheets": detected_grades,
                                "date_from": date_from.strftime("%d/%m/%Y"),
                                "date_to": date_to.strftime("%d/%m/%Y"),
                                "academic_year_start_month": academic_year_start_month,
                            }

                            status_box.write("1/3 Validating Excel rows & curriculum spellings...")
                            analyzer = SteamDataAnalyzer(excel_tmp, config)
                            analyzer.load()
                            metrics = analyzer.compute_metrics()

                            reporting_info = metrics.get("reporting", {})
                            invalid_dates = reporting_info.get("invalid_date_count", 0)
                            invalid_details = reporting_info.get("invalid_date_details", [])
                            grade_sheet_errs = reporting_info.get("invalid_grade_cells", [])
                            single_row_alerts = reporting_info.get("single_row_closure_alerts", [])
                            spelling_errs = reporting_info.get("spelling_errors", [])
                            monthly_kpis = metrics.get("monthly_kpis", {})

                            # ── UNIFIED GATE 1 (1A–1D): Collect ALL Errors Together for Single-Pass Fixing ──
                            structured_errors = _parse_structured_errors(
                                invalid_details=invalid_details if invalid_dates > 0 else [],
                                grade_sheet_errs=grade_sheet_errs,
                                single_row_alerts=single_row_alerts,
                                spelling_errs=spelling_errs,
                            )

                            if structured_errors:
                                status_box.update(
                                    label=f"Blocked: {len(structured_errors)} workbook error(s) found.",
                                    state="error",
                                    expanded=False,
                                )
                                st.session_state.pop("generated_report", None)
                                safe_sch = "".join(c if c.isalnum() else "_" for c in school_name.strip()) or "School"
                                err_xlsx_bytes = build_validation_errors_excel(
                                    structured_errors,
                                    master_catalog=analyzer.master_catalog,
                                )
                                st.session_state["validation_report"] = {
                                    "school_name": school_name.strip(),
                                    "total_errors": len(structured_errors),
                                    "counts": {
                                        "Invalid Session Dates": len(invalid_details) if invalid_dates > 0 else 0,
                                        "Invalid Grade Completion Cells": len(grade_sheet_errs),
                                        "Incomplete / Summary Rows": len(single_row_alerts),
                                        "Curriculum Spelling Mismatches": len(spelling_errs),
                                    },
                                    "rows": structured_errors,
                                    "excel_bytes": err_xlsx_bytes,
                                    "file_name": f"{safe_sch}_Validation_Errors_To_Fix.xlsx",
                                }
                            elif monthly_kpis.get("total_sessions", 0) == 0 and monthly_kpis.get("total_no_shows", 0) == 0:
                                # ── GATE 1E: Hard-Block on Empty Reporting Month ──
                                status_box.update(label="Blocked: No sessions in selected month.", state="error", expanded=False)
                                st.session_state.pop("generated_report", None)
                                st.error(
                                    f"🛑 **Report Blocked — No Sessions Found for {date_to.strftime('%B %Y')}:**\n\n"
                                    f"Zero conducted sessions or no-shows were found between **{date_from.strftime('%d/%m/%Y')}** and "
                                    f"**{date_to.strftime('%d/%m/%Y')}**. Please verify your Report Start/End Dates or check your Excel dates."
                                )
                            else:
                                # Sync only current reporting month's sessions + curriculum status to Master Google Sheet
                                status_box.write("2/3 Syncing current month to Master Google Sheet...")
                                session_payload, curriculum_payload = analyzer.build_sync_payload()
                                rep_start_str = date_from.strftime("%Y-%m-%d")
                                rep_end_str = date_to.strftime("%Y-%m-%d")
                                monthly_session_payload = [
                                    s for s in session_payload
                                    if rep_start_str <= s.get("Date", "") <= rep_end_str
                                ]
                                sync_ok, sync_msg = sync_school_workbook(
                                    school_name=school_name.strip(),
                                    school_location=school_location.strip(),
                                    academic_year=academic_year,
                                    session_records=monthly_session_payload,
                                    curriculum_records=curriculum_payload,
                                )

                                status_box.write("3/3 Rendering A3 Executive PDF preview...")
                                report_month = date_to.strftime("%B")
                                charts = build_all_charts(metrics, report_month)

                                b64_logo = base64.b64encode(logo_bytes_val).decode()
                                school_logo_uri = f"data:{logo_mime_val};base64,{b64_logo}"

                                act_tmp_dir = tmp_path / "activity_images"
                                act_tmp_dir.mkdir()
                                has_any_photos = False
                                for g, photo_items in resolved_grade_photos.items():
                                    if photo_items:
                                        has_any_photos = True
                                        g_num = ROMAN_GRADES.index(g)
                                        g_folder = act_tmp_dir / f"grade{g_num}"
                                        g_folder.mkdir(exist_ok=True)
                                        for f_idx, p_obj in enumerate(photo_items):
                                            (g_folder / f"img_{f_idx}_{p_obj['name']}").write_bytes(p_obj["bytes"])

                                gallery_rows, rows, distribution, block_h = [], 0, [], 250
                                if has_any_photos:
                                    temp_gallery = build_activity_gallery(act_tmp_dir, max_images=6)
                                    max_cols, rows, distribution = calculate_optimal_grid(len(temp_gallery))
                                    available_height = 1088 - 50
                                    available_width = 1587 - 36
                                    block_h = int((available_height - max(0, rows - 1)) / max(1, rows)) - 8
                                    uniform_block_w = int((available_width - 12) / max(1, max_cols)) - 8
                                    full_gallery = build_activity_gallery(
                                        act_tmp_dir,
                                        block_w=uniform_block_w,
                                        block_h=block_h,
                                        title_h=18,
                                        pad=8,
                                        gap=4,
                                        max_images=6,
                                        jpeg_quality=90,
                                    )
                                    cursor = 0
                                    for row_count in distribution:
                                        gallery_rows.append(full_gallery[cursor : cursor + row_count])
                                        cursor += row_count

                                # Keep dark-BG white-wordmark logo for the dark-navy A3 PDF header
                                context = {
                                    "school_name": school_name.strip(),
                                    "school_location": school_location.strip(),
                                    "academic_year": academic_year,
                                    "company_name": "CognoSpace Experiential Learning",
                                    "report_subtitle": "Experiential Learning Progress Across All Grades",
                                    "school_logo": school_logo_uri,
                                    "company_logo": path_to_data_uri(ROOT / "logos" / "company_logo.png"),
                                    "report_month": report_month,
                                    "hex_photo_strip": "",
                                    "observation_icons": [icon_observation(i) for i in range(4)],
                                    "gallery_rows": gallery_rows,
                                    "gallery_rows_count": rows,
                                    "gallery_distribution": distribution,
                                    "block_h": block_h,
                                    "icon_camera": icon_camera_outline(),
                                    "icon_gallery": icon_gallery_outline(),
                                    **charts,
                                    **metrics,
                                }

                                env = Environment(
                                    loader=FileSystemLoader(str(ROOT / "templates")),
                                    autoescape=select_autoescape(["html"]),
                                )

                                p1_html = env.get_template("steam_report.html").render(**context)
                                p1_html_path = tmp_path / "page1.html"
                                p1_pdf_path = tmp_path / "page1.pdf"
                                p1_html_path.write_text(p1_html, encoding="utf-8")

                                if not render_html_to_pdf(p1_html_path, p1_pdf_path):
                                    status_box.update(label="PDF rendering failed.", state="error", expanded=False)
                                    st.session_state.pop("generated_report", None)
                                    st.error("❌ PDF generation failed on the server. Please verify `packages.txt` includes `chromium`.")
                                else:
                                    writer = PdfWriter()
                                    writer.append(str(p1_pdf_path))

                                    p2_html = None
                                    if gallery_rows:
                                        p2_html = env.get_template("steam_report_gallery.html").render(**context)
                                        p2_html_path = tmp_path / "page2.html"
                                        p2_pdf_path = tmp_path / "page2.pdf"
                                        p2_html_path.write_text(p2_html, encoding="utf-8")
                                        if render_html_to_pdf(p2_html_path, p2_pdf_path):
                                            writer.append(str(p2_pdf_path))

                                    final_buf = io.BytesIO()
                                    writer.write(final_buf)
                                    final_pdf_bytes = final_buf.getvalue()

                                    safe_name = "".join(c if c.isalnum() else "_" for c in school_name.strip())
                                    st.session_state["generated_report"] = {
                                        "school_name": school_name.strip(),
                                        "report_month": report_month,
                                        "academic_year": academic_year,
                                        "file_name": f"{safe_name}_CognoSpace_Dashboard_{report_month}.pdf",
                                        "pdf_bytes": final_pdf_bytes,
                                        "p1_html": p1_html,
                                        "p2_html": p2_html,
                                        "monthly_kpis": metrics["monthly_kpis"],
                                        "cumulative_kpis": metrics["cumulative_kpis"],
                                        "reporting": metrics.get("reporting", {}),
                                        "portal_insights": metrics.get("portal_insights", {}),
                                        "sync_ok": sync_ok,
                                        "sync_msg": sync_msg,
                                    }
                                    status_box.update(label="Report preview ready!", state="complete", expanded=False)
                    except KeyError as ke:
                        status_box.update(label="Missing column in Excel.", state="error", expanded=False)
                        st.session_state.pop("generated_report", None)
                        st.error(f"❌ **Missing Column in Excel:** {ke}. Please check the Educator Guide tab for required column names.")
                    except ValueError as ve:
                        status_box.update(label="Configuration error.", state="error", expanded=False)
                        st.session_state.pop("generated_report", None)
                        st.error(f"❌ **Configuration Error:** {ve}")
                    except Exception as exc:
                        status_box.update(label="Unexpected error.", state="error", expanded=False)
                        st.session_state.pop("generated_report", None)
                        st.error(f"❌ **Unexpected Error:** {exc}")

    # ── Persistent Downloadable Validation Error Report (When Workbook Needs Fixes) ──
    if "validation_report" in st.session_state:
        vrep = st.session_state["validation_report"]
        st.error(
            f"🛑 **Report Blocked — {vrep['total_errors']} Total Error(s) Found in `{vrep['school_name']}` Workbook:**\n\n"
            "Download the complete error checklist below, fix all listed rows/cells in your Excel sheet at once, and re-upload."
        )

        cnt_items = [(k, v) for k, v in vrep["counts"].items() if v > 0]
        if cnt_items:
            ecols = st.columns(len(cnt_items))
            for idx_c, (c_lbl, c_val) in enumerate(cnt_items):
                ecols[idx_c].metric(c_lbl, c_val)

        st.download_button(
            label=f"📥 Download Complete Error Report ({vrep['total_errors']} Errors + Valid Curriculum List .xlsx)",
            data=vrep["excel_bytes"],
            file_name=vrep["file_name"],
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            type="primary",
            use_container_width=True,
        )

        with st.expander(f"📋 View All {vrep['total_errors']} Error(s) on Screen", expanded=True):
            st.dataframe(pd.DataFrame(vrep["rows"]), use_container_width=True, hide_index=True)

    # ── Persistent Full-Report Preview & Download Section ──
    if "generated_report" in st.session_state:
        rep = st.session_state["generated_report"]
        reporting_info = rep.get("reporting", {})
        auto_healed = reporting_info.get("auto_healed_dates", [])
        if auto_healed:
            st.info(
                f"✨ **Auto-Repaired Date Format(s):** {len(auto_healed)} date typo(s) in your workbook "
                f"were automatically corrected ({', '.join(auto_healed[:6])}{'...' if len(auto_healed) > 6 else ''})."
            )

        st.success(
            f"✅ Report preview generated for **{rep['school_name']} — {rep['report_month']} {rep['academic_year']}**! "
            "Verify the numbers below before downloading."
        )

        if rep.get("sync_ok"):
            st.caption(f"☁️ **Master Database:** {rep.get('sync_msg', '')}")
        elif is_sync_configured() and rep.get("sync_msg"):
            st.warning(f"☁️ **Master Database Sync Notice:** {rep['sync_msg']}")

        mk = rep["monthly_kpis"]
        ck = rep["cumulative_kpis"]
        render_animated_kpi_cards(
            cards=[
                {
                    "label": "Grades Covered",
                    "value": int(mk["grades_covered"]),
                    "badge": str(mk["grades_range"]),
                    "accent": "sky",
                    "icon": "layers",
                    "help": "Distinct active grades with at least one conducted session (Class Conducted = 1) in this reporting month.",
                },
                {
                    "label": "Monthly Activities",
                    "value": int(mk["total_activities"]),
                    "accent": "orange",
                    "icon": "sparkles",
                    "help": "Unique (Grade, Activity Performed) pairs with Class Conducted = 1 and a filled Sub Module in this reporting month.",
                },
                {
                    "label": "Monthly Sessions",
                    "value": int(mk["total_sessions"]),
                    "accent": "indigo",
                    "icon": "calendar",
                    "help": "Total conducted class rows (Class Conducted = 1) in the Feedback sheet during this reporting month.",
                },
                {
                    "label": "Monthly No-Shows",
                    "value": int(mk["total_no_shows"]),
                    "accent": "rose",
                    "icon": "alert",
                    "help": "Total scheduled class rows marked Class Conducted = 0 during this reporting month.",
                },
                {
                    "label": "YTD Completion",
                    "value": int(ck["completion_rate"]),
                    "suffix": "%",
                    "ring_pct": float(ck["completion_rate"]),
                    "accent": "emerald",
                    "icon": "ring",
                    "help": "Lessons across all Grade tabs with at least one section marked Done up to the Report End Date ÷ Total planned lessons for the full academic year.",
                },
            ],
            show_formula_bar=True,
            height=174,
        )

        # ── Web-Portal-Only Intelligence Panel (Not included in PDF) ──
        insights = rep.get("portal_insights", {})
        inferred_notes = insights.get("inferred_status_notes", []) if insights else []
        if insights:
            no_show_recs = insights.get("no_show_records", [])
            holiday_blks = insights.get("holiday_blocks", [])
            intent_recs = insights.get("intention_records", [])
            intent_counts = insights.get("intention_counts", {})
            pos_list = insights.get("positive_highlights", [])
            neg_list = insights.get("negative_concerns", [])
            reason_counts = insights.get("no_show_reason_counts", {})

            with st.expander(
                f"🧠 Portal Intelligence (Internal View Only — Not Printed in PDF): "
                f"{len(intent_recs)} Analyzed Comment(s) · {len(no_show_recs)} Session No-Show(s) · "
                f"{len(holiday_blks)} Holiday/Exam Closure(s) · {len(neg_list)} Concern(s)",
                expanded=bool(neg_list or holiday_blks or inferred_notes),
            ):
                if inferred_notes:
                    st.info(
                        "**Auto-Classified Blank Status Rows:** "
                        + " | ".join(inferred_notes[:8])
                        + (" ..." if len(inferred_notes) > 8 else "")
                    )

                ins_tab1, ins_tab2, ins_tab3, ins_tab4 = st.tabs([
                    f"🎯 Comment Intentions & Signals ({len(intent_recs)})",
                    f"🚫 Session No-Show Breakdown ({len(no_show_recs)})",
                    f"🗓️ Holidays & Exam Closures ({len(holiday_blks)})",
                    f"💬 Positive vs. Negative Split ({len(pos_list) + len(neg_list)})",
                ])

                with ins_tab1:
                    if intent_counts:
                        ic_cols = st.columns(min(4, len(intent_counts)))
                        for idx, (ic_lbl, ic_cnt) in enumerate(sorted(intent_counts.items(), key=lambda x: -x[1])):
                            ic_cols[idx % len(ic_cols)].metric(ic_lbl, ic_cnt)
                    if intent_recs:
                        st.dataframe(pd.DataFrame(intent_recs), use_container_width=True, hide_index=True)
                    else:
                        st.caption("No feedback comments entered for this reporting month.")

                with ins_tab2:
                    if reason_counts:
                        rc_cols = st.columns(min(4, len(reason_counts)))
                        for idx, (r_label, r_cnt) in enumerate(sorted(reason_counts.items(), key=lambda x: -x[1])):
                            rc_cols[idx % len(rc_cols)].metric(r_label, r_cnt)
                    if no_show_recs:
                        st.dataframe(pd.DataFrame(no_show_recs), use_container_width=True, hide_index=True)
                    else:
                        st.caption("Zero Session No-Shows recorded for this reporting month.")

                with ins_tab3:
                    if holiday_blks:
                        st.caption(
                            "Single-day or multi-day Holiday & Exam entries are tracked here."
                        )
                        st.dataframe(pd.DataFrame(holiday_blks), use_container_width=True, hide_index=True)
                    else:
                        st.caption("No blank-status holiday or exam closures logged in this reporting period.")

                with ins_tab4:
                    fb_col1, fb_col2 = st.columns(2)
                    with fb_col1:
                        st.markdown("**🌟 Positive Classroom Highlights**")
                        if pos_list:
                            st.dataframe(pd.DataFrame(pos_list), use_container_width=True, hide_index=True)
                        else:
                            st.caption("No detailed positive comments entered for this month.")
                    with fb_col2:
                        st.markdown("**⚠️ Negative Feedback & Action Items**")
                        if neg_list:
                            st.dataframe(pd.DataFrame(neg_list), use_container_width=True, hide_index=True)
                        else:
                            st.caption("No negative feedback or operational concerns logged this month.")

        # ── Interactive KPI & Chart Calculation Helper (Works on All Devices) ──
        render_kpi_help_guide(expanded=False)

        # ── GATE 3: Show Unverified Preview Banner Until Teacher Confirms ──
        is_currently_verified = bool(st.session_state.get("confirm_report_accuracy", False))
        st.markdown("### 👁️ Full Report Preview")
        if not is_currently_verified:
            st.markdown(
                '<div class="draft-banner">⚠️ REVIEW REQUIRED BEFORE SENDING — Please inspect the preview below and tick the confirmation box to unlock the PDF download.</div>',
                unsafe_allow_html=True,
            )

        if rep.get("p2_html"):
            prev_tab1, prev_tab2 = st.tabs([
                "📄 Page 1 — Executive STEAM Dashboard",
                "📸 Page 2 — Activity Showcase Gallery",
            ])
            with prev_tab1:
                render_scaled_html_preview(rep["p1_html"], preview_height=820)
            with prev_tab2:
                render_scaled_html_preview(rep["p2_html"], preview_height=820)
        else:
            render_scaled_html_preview(rep["p1_html"], preview_height=820)

        # ── GATE 2: Mandatory Teacher Sign-Off Before Unlocking Download ──
        has_soft_alerts = bool(inferred_notes or auto_healed)
        if has_soft_alerts:
            st.warning(
                "⚠️ **Action Required Before Downloading:** Some rows or dates in your sheet were auto-repaired "
                "or inferred from blank cells (see details above). Please inspect the numbers in the preview carefully."
            )
            verified_ok = st.checkbox(
                "✅ I have reviewed the auto-corrected dates/rows above and confirm these report numbers are accurate to share with the school.",
                key="confirm_report_accuracy",
            )
        else:
            verified_ok = st.checkbox(
                "✅ I confirm the school name, logo, and monthly metrics in the preview above are accurate to share with the school.",
                key="confirm_report_accuracy",
            )

        st.download_button(
            label="📥 Download Official PDF Report  →" if verified_ok else "🔒 Tick the Confirmation Box Above to Unlock PDF Download",
            data=rep["pdf_bytes"],
            file_name=rep["file_name"],
            mime="application/pdf",
            type="primary",
            disabled=not verified_ok,
            use_container_width=True,
        )

# ══════════════════════════════════════════════════════════════
# TAB 2: LIVE INTERACTIVE ANALYTICS (FILTERABLE KPIs & CHARTS)
# ══════════════════════════════════════════════════════════════
with tab_live:
    st.subheader("📈 Live Interactive STEAM Analytics")
    st.markdown(
        """
        <div class="info-card">
        <strong>Explore Your Uploaded Workbook in Real Time!</strong> Filter by Date Window, Grade, Section, or STEAM Module
        below—and hover over any KPI card, bar, line point, or slice to inspect live metrics.
        </div>
        """,
        unsafe_allow_html=True,
    )

    if excel_bytes_val is None:
        st.info(
            "📤 **No Excel File Uploaded Yet:** Upload your `school_feedback.xlsx` file on the "
            "**📊 Generate Monthly Report** tab (Step 2) to unlock live interactive charts and filters here."
        )
    else:
        try:
            live_sess_df, live_curr_df = prepare_live_workbook_datasets(excel_bytes_val)
        except Exception as live_err:
            live_sess_df, live_curr_df = pd.DataFrame(), pd.DataFrame()
            st.error(f"❌ Could not parse workbook for live analytics: {live_err}")

        if live_sess_df.empty and live_curr_df.empty:
            st.warning("⚠️ No valid session or curriculum rows were found in the uploaded Excel file.")
        else:
            # ── Interactive Filter Control Panel ──
            all_grades = sorted(
                set(
                    (live_sess_df["Grade"].unique().tolist() if not live_sess_df.empty else [])
                    + (live_curr_df["Grade"].unique().tolist() if not live_curr_df.empty else [])
                ),
                key=lambda g: ROMAN_GRADES.index(g) if g in ROMAN_GRADES else 99,
            )
            all_sections = sorted(
                [s for s in live_sess_df["Section"].unique().tolist() if s != "—"]
                if not live_sess_df.empty
                else []
            )
            all_modules = sorted(
                set(
                    (live_sess_df["Module"].unique().tolist() if not live_sess_df.empty else [])
                    + (live_curr_df["Module"].unique().tolist() if not live_curr_df.empty else [])
                )
            )

            min_dt = live_sess_df["Date"].min() if not live_sess_df.empty else date_from
            max_dt = live_sess_df["Date"].max() if not live_sess_df.empty else date_to
            if min_dt > max_dt:
                min_dt, max_dt = max_dt, min_dt

            with st.container(border=True):
                st.markdown('<div class="step-badge">INTERACTIVE STUDIO FILTERS</div>', unsafe_allow_html=True)
                f_c1, f_c2, f_c3, f_c4 = st.columns([1.4, 1.1, 1.0, 1.3])
                with f_c1:
                    live_date_range = st.date_input(
                        "Date Window",
                        value=(min_dt, max_dt),
                        min_value=min_dt,
                        max_value=max_dt,
                        format="DD/MM/YYYY",
                        key=f"live_dates_{draft_id}",
                        help="Select any start and end date (single month, quarter, or full academic year).",
                    )
                with f_c2:
                    sel_grades = st.multiselect(
                        "Grades",
                        options=all_grades,
                        default=all_grades,
                        key=f"live_grades_{draft_id}",
                    )
                with f_c3:
                    sel_sections = st.multiselect(
                        "Sections",
                        options=all_sections,
                        default=all_sections,
                        key=f"live_secs_{draft_id}",
                    )
                with f_c4:
                    sel_modules = st.multiselect(
                        "STEAM Modules",
                        options=all_modules,
                        default=all_modules,
                        key=f"live_mods_{draft_id}",
                    )

            if isinstance(live_date_range, (tuple, list)) and len(live_date_range) == 2:
                filt_start, filt_end = live_date_range[0], live_date_range[1]
            elif isinstance(live_date_range, (tuple, list)) and len(live_date_range) == 1:
                filt_start = filt_end = live_date_range[0]
            else:
                filt_start = filt_end = live_date_range

            active_grades = sel_grades if sel_grades else all_grades
            active_modules = sel_modules if sel_modules else all_modules

            # ── Apply Filters to Sessions & Curriculum DataFrames ──
            filt_sess = live_sess_df.copy()
            if not filt_sess.empty:
                filt_sess = filt_sess[
                    (filt_sess["Date"] >= filt_start)
                    & (filt_sess["Date"] <= filt_end)
                    & (filt_sess["Grade"].isin(active_grades))
                    & (filt_sess["Module"].isin(active_modules))
                ]
                if all_sections and sel_sections:
                    filt_sess = filt_sess[filt_sess["Section"].isin(sel_sections + ["—"])]

            filt_curr = live_curr_df.copy()
            if not filt_curr.empty:
                filt_curr = filt_curr[
                    (filt_curr["Grade"].isin(active_grades))
                    & (filt_curr["Module"].isin(active_modules))
                ]

            # ── Compute Live KPIs Matching Official Report Logic ──
            conducted_df = filt_sess[filt_sess["Conducted"] == 1] if not filt_sess.empty else pd.DataFrame()
            noshow_df = filt_sess[filt_sess["Conducted"] == 0] if not filt_sess.empty else pd.DataFrame()

            live_grades_cov = conducted_df["Grade"].nunique() if not conducted_df.empty else 0
            valid_act_df = (
                conducted_df[(conducted_df["Sub_Module"] != "") & (conducted_df["Activity"] != "")]
                if not conducted_df.empty
                else pd.DataFrame()
            )
            live_unique_acts = (
                len(valid_act_df.drop_duplicates(subset=["Grade", "Activity_Key"]))
                if not valid_act_df.empty
                else 0
            )
            live_sessions_cnt = len(conducted_df)
            live_noshows_cnt = len(noshow_df)

            total_planned_lessons = len(filt_curr) if not filt_curr.empty else 0
            completed_lessons_cnt = 0
            if not filt_curr.empty:
                for _, crow in filt_curr.iterrows():
                    sec_map: dict[str, datetime.date] = crow["Section_Dates"]
                    if sel_sections:
                        matching_dates = [d for s, d in sec_map.items() if s in sel_sections and filt_start <= d <= filt_end]
                    else:
                        matching_dates = [d for d in sec_map.values() if filt_start <= d <= filt_end]
                    if matching_dates:
                        completed_lessons_cnt += 1

            live_completion_pct = round((completed_lessons_cnt / total_planned_lessons) * 100) if total_planned_lessons > 0 else 0

            render_animated_kpi_cards(
                cards=[
                    {
                        "label": "Active Grades",
                        "value": int(live_grades_cov),
                        "accent": "sky",
                        "icon": "layers",
                        "help": "Distinct grades with at least one conducted session in the filtered window.",
                    },
                    {
                        "label": "Unique Activities",
                        "value": int(live_unique_acts),
                        "accent": "orange",
                        "icon": "sparkles",
                        "help": "Unique (Grade, Activity) pairs conducted with a filled Sub Module in the filtered window.",
                    },
                    {
                        "label": "Conducted Sessions",
                        "value": int(live_sessions_cnt),
                        "accent": "indigo",
                        "icon": "calendar",
                        "help": "Total conducted class rows (Class Conducted = 1) matching your filters.",
                    },
                    {
                        "label": "Scheduled No-Shows",
                        "value": int(live_noshows_cnt),
                        "accent": "rose",
                        "icon": "alert",
                        "help": "Total cancelled/holiday scheduled class rows (Class Conducted = 0) matching your filters.",
                    },
                    {
                        "label": "Completion Rate",
                        "value": int(live_completion_pct),
                        "suffix": "%",
                        "badge": f"{completed_lessons_cnt}/{total_planned_lessons}",
                        "ring_pct": float(live_completion_pct),
                        "accent": "emerald",
                        "icon": "ring",
                        "help": "Filtered curriculum lessons with Done dates inside the selected date window ÷ Filtered planned lessons.",
                    },
                ],
                show_formula_bar=True,
                height=174,
            )

            # ── Row 1 of Interactive Studio Charts ──
            ch_col1, ch_col2 = st.columns(2)

            with ch_col1:
                with st.container(border=True):
                    st.markdown("##### 📊 Activities Conducted vs. Planned Per Grade")
                    grade_chart_rows: list[dict[str, Any]] = []
                    for g in active_grades:
                        act_cnt = (
                            len(valid_act_df[valid_act_df["Grade"] == g].drop_duplicates(subset=["Activity_Key"]))
                            if not valid_act_df.empty
                            else 0
                        )
                        plan_cnt = len(filt_curr[filt_curr["Grade"] == g]) if not filt_curr.empty else 0
                        grade_chart_rows.append({"Grade": g, "Metric": "Activities Conducted", "Count": act_cnt})
                        grade_chart_rows.append({"Grade": g, "Metric": "Planned Curriculum", "Count": plan_cnt})

                    df_gchart = pd.DataFrame(grade_chart_rows)
                    if not df_gchart.empty:
                        hover_bar = alt.selection_point(
                            on="pointerover",
                            clear="pointerout",
                            empty=False,
                        )
                        bar_grade = (
                            alt.Chart(df_gchart)
                            .mark_bar(
                                cornerRadiusTopLeft=6,
                                cornerRadiusTopRight=6,
                                stroke="#171821",
                                cursor="pointer",
                            )
                            .encode(
                                x=alt.X("Grade:N", sort=active_grades, title="Grade", axis=alt.Axis(labelAngle=0)),
                                y=alt.Y("Count:Q", title="Activities / Lessons"),
                                xOffset="Metric:N",
                                color=alt.Color(
                                    "Metric:N",
                                    scale=alt.Scale(
                                        domain=["Activities Conducted", "Planned Curriculum"],
                                        range=["#e86a17", "#4c4975"],
                                    ),
                                    legend=alt.Legend(orient="top", title=None),
                                ),
                                fillOpacity=alt.condition(hover_bar, alt.value(1.0), alt.value(0.8)),
                                strokeWidth=alt.condition(hover_bar, alt.value(3.2), alt.value(0)),
                                tooltip=[
                                    alt.Tooltip("Grade:N", title="Grade"),
                                    alt.Tooltip("Metric:N", title="Category"),
                                    alt.Tooltip("Count:Q", title="Count"),
                                ],
                            )
                            .add_params(hover_bar)
                            .properties(height=320)
                        )
                        st.altair_chart(bar_grade, use_container_width=True)
                    else:
                        st.caption("No grade data available for the selected filters.")

            with ch_col2:
                with st.container(border=True):
                    st.markdown("##### 📈 Monthly & Cumulative Session Completion Trend")
                    if not conducted_df.empty:
                        trend_df = (
                            conducted_df.groupby(["Month", "Month_Label"], as_index=False)
                            .size()
                            .rename(columns={"size": "Monthly Sessions"})
                            .sort_values("Month")
                        )
                        trend_df["Cumulative Sessions"] = trend_df["Monthly Sessions"].cumsum()
                        trend_long = trend_df.melt(
                            id_vars=["Month", "Month_Label"],
                            value_vars=["Monthly Sessions", "Cumulative Sessions"],
                            var_name="Series",
                            value_name="Sessions",
                        )
                        month_order = trend_df["Month_Label"].tolist()

                        hover_pt = alt.selection_point(
                            fields=["Month_Label"],
                            on="pointerover",
                            clear="pointerout",
                            nearest=True,
                            empty=False,
                        )
                        base_trend = alt.Chart(trend_long).encode(
                            x=alt.X("Month_Label:N", sort=month_order, title="Month", axis=alt.Axis(labelAngle=0)),
                        )
                        lines = base_trend.mark_line(strokeWidth=3).encode(
                            y=alt.Y("Sessions:Q", title="Sessions Delivered"),
                            color=alt.Color(
                                "Series:N",
                                scale=alt.Scale(
                                    domain=["Monthly Sessions", "Cumulative Sessions"],
                                    range=["#e86a17", "#4c4975"],
                                ),
                                legend=alt.Legend(orient="top", title=None),
                            ),
                        )
                        points = (
                            base_trend.mark_circle(stroke="#ffffff", strokeWidth=2, cursor="pointer")
                            .encode(
                                y=alt.Y("Sessions:Q"),
                                color=alt.Color(
                                    "Series:N",
                                    scale=alt.Scale(
                                        domain=["Monthly Sessions", "Cumulative Sessions"],
                                        range=["#e86a17", "#4c4975"],
                                    ),
                                ),
                                size=alt.condition(hover_pt, alt.value(280), alt.value(80)),
                                tooltip=[
                                    alt.Tooltip("Month_Label:N", title="Month"),
                                    alt.Tooltip("Series:N", title="Metric"),
                                    alt.Tooltip("Sessions:Q", title="Sessions"),
                                ],
                            )
                            .add_params(hover_pt)
                        )
                        hover_rule = (
                            alt.Chart(trend_df)
                            .mark_rule(color="#d6c7b8", strokeDash=[4, 4], strokeWidth=1.5)
                            .encode(
                                x=alt.X("Month_Label:N", sort=month_order),
                                opacity=alt.condition(hover_pt, alt.value(0.9), alt.value(0)),
                                tooltip=[
                                    alt.Tooltip("Month_Label:N", title="Month"),
                                    alt.Tooltip("Monthly Sessions:Q", title="Monthly Sessions"),
                                    alt.Tooltip("Cumulative Sessions:Q", title="YTD Cumulative"),
                                ],
                            )
                        )
                        st.altair_chart((lines + hover_rule + points).properties(height=320), use_container_width=True)
                    else:
                        st.caption("Zero conducted sessions in the selected filter range.")

            # ── Row 2 of Interactive Studio Charts ──
            ch_col3, ch_col4 = st.columns(2)

            with ch_col3:
                with st.container(border=True):
                    st.markdown("##### 🍩 Sub-Module Distribution (Unique Activities)")
                    if not valid_act_df.empty:
                        dedup_sub = valid_act_df.drop_duplicates(subset=["Grade", "Activity_Key"])
                        sub_counts = (
                            dedup_sub.groupby("Sub_Module", as_index=False)
                            .size()
                            .rename(columns={"size": "Activities"})
                            .sort_values(["Activities", "Sub_Module"], ascending=[False, True])
                            .reset_index(drop=True)
                        )
                        sub_counts["Rank"] = sub_counts.index
                        total_sub_acts = max(1, int(sub_counts["Activities"].sum()))
                        sub_counts["Share"] = (sub_counts["Activities"] / total_sub_acts * 100).round(1).astype(str) + "%"

                        sub_domain = sub_counts["Sub_Module"].tolist()
                        sub_palette = [
                            "#e86a17", "#4c4975", "#2563eb", "#10b981", "#f59e0b",
                            "#8b5cf6", "#ec4899", "#06b6d4", "#ef4444", "#14b8a6",
                            "#6366f1", "#f97316", "#84cc16", "#a855f7", "#0284c7",
                            "#d946ef", "#059669", "#dc2626", "#57534e", "#171821",
                        ]
                        color_range = [sub_palette[i % len(sub_palette)] for i in range(len(sub_domain))]

                        hover_slice = alt.selection_point(
                            fields=["Sub_Module"],
                            on="pointerover",
                            clear="pointerout",
                            empty=False,
                        )
                        base_donut = alt.Chart(sub_counts).encode(
                            theta=alt.Theta("Activities:Q", stack=True),
                            order=alt.Order("Rank:Q", sort="ascending"),
                            color=alt.Color(
                                "Sub_Module:N",
                                title="Sub Module",
                                scale=alt.Scale(domain=sub_domain, range=color_range),
                            ),
                            tooltip=[
                                alt.Tooltip("Sub_Module:N", title="Sub Module"),
                                alt.Tooltip("Activities:Q", title="Unique Activities"),
                                alt.Tooltip("Share:N", title="Share"),
                            ],
                        )
                        donut_main = base_donut.mark_arc(
                            innerRadius=54,
                            outerRadius=108,
                            padAngle=0.02,
                            cornerRadius=4,
                        ).encode(
                            fillOpacity=alt.condition(hover_slice, alt.value(1.0), alt.value(0.84)),
                        )
                        donut_pop = (
                            base_donut.mark_arc(
                                innerRadius=50,
                                outerRadius=128,
                                padAngle=0.02,
                                cornerRadius=5,
                                stroke="#ffffff",
                                strokeWidth=2.5,
                                cursor="pointer",
                            )
                            .encode(
                                fillOpacity=alt.condition(hover_slice, alt.value(1.0), alt.value(0.001)),
                                strokeOpacity=alt.condition(hover_slice, alt.value(1.0), alt.value(0.0)),
                            )
                            .add_params(hover_slice)
                        )
                        donut_chart = (donut_main + donut_pop).properties(height=320)
                        st.altair_chart(donut_chart, use_container_width=True)
                    else:
                        st.caption("No sub-module activity data for the selected filters.")

            with ch_col4:
                with st.container(border=True):
                    st.markdown("##### 🧱 STEAM Module Mix Across Grades")
                    if not valid_act_df.empty:
                        dedup_mod = valid_act_df.drop_duplicates(subset=["Grade", "Activity_Key"])
                        mod_grade_df = (
                            dedup_mod.groupby(["Grade", "Module"], as_index=False)
                            .size()
                            .rename(columns={"size": "Activities"})
                        )
                        hover_stack = alt.selection_point(
                            on="pointerover",
                            clear="pointerout",
                            empty=False,
                        )
                        stacked_mod = (
                            alt.Chart(mod_grade_df)
                            .mark_bar(
                                cornerRadiusTopLeft=4,
                                cornerRadiusTopRight=4,
                                stroke="#171821",
                                cursor="pointer",
                            )
                            .encode(
                                x=alt.X("Grade:N", sort=active_grades, title="Grade", axis=alt.Axis(labelAngle=0)),
                                y=alt.Y("Activities:Q", title="Unique Activities"),
                                color=alt.Color(
                                    "Module:N",
                                    scale=alt.Scale(
                                        range=["#e86a17", "#4c4975", "#0284c7", "#16a34a", "#f59e0b"]
                                    ),
                                    legend=alt.Legend(orient="top", title=None),
                                ),
                                fillOpacity=alt.condition(hover_stack, alt.value(1.0), alt.value(0.8)),
                                strokeWidth=alt.condition(hover_stack, alt.value(3.2), alt.value(0)),
                                tooltip=[
                                    alt.Tooltip("Grade:N", title="Grade"),
                                    alt.Tooltip("Module:N", title="Module"),
                                    alt.Tooltip("Activities:Q", title="Unique Activities"),
                                ],
                            )
                            .add_params(hover_stack)
                            .properties(height=320)
                        )
                        st.altair_chart(stacked_mod, use_container_width=True)
                    else:
                        st.caption("No module distribution data for the selected filters.")

            # ── Interactive Session Drill-Down Table & CSV Download ──
            with st.expander(f"📋 View & Export Filtered Session Records ({len(filt_sess)} rows)", expanded=False):
                if not filt_sess.empty:
                    display_cols = ["Date", "Grade", "Section", "Status", "Module", "Sub_Module", "Activity"]
                    st.dataframe(
                        filt_sess[display_cols].sort_values(["Date", "Grade", "Section"], ascending=[False, True, True]),
                        use_container_width=True,
                        hide_index=True,
                    )
                    st.download_button(
                        label="📥 Download Filtered Data (.csv)",
                        data=filt_sess[display_cols].to_csv(index=False).encode("utf-8"),
                        file_name="filtered_steam_analytics.csv",
                        mime="text/csv",
                    )
                else:
                    st.caption("No session rows match the active filters.")

# ══════════════════════════════════════════════════════════════
# TAB 3: ACTIVITY EXECUTION ADVISOR (CROSS-SCHOOL INTELLIGENCE)
# ══════════════════════════════════════════════════════════════
with tab_advisor:
    st.subheader("🎯 Activity Execution Advisor & Cross-School Intelligence")
    st.markdown(
        """
        <div class="info-card">
        <strong>Turn Historical Classroom Feedback into Actionable Execution Plans!</strong> Every report generated 
        automatically syncs anonymized session insights and curriculum progress to your Master Google Sheet—powering 
        pre-class preparation briefs and school catch-up recommendations.
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not is_sync_configured():
        st.warning(
            "⚠️ **Google Sheets Sync Not Configured Yet:** Add `[gcp_service_account]` and `[google_sheets]` "
            "to `.streamlit/secrets.toml` (or Streamlit Cloud Secrets) to enable persistent cross-school memory."
        )
    else:
        top_bar1, top_bar2 = st.columns([4, 1])
        with top_bar2:
            if st.button("🔄 Refresh Master Data", use_container_width=True):
                load_master_sessions.clear()
                load_master_curriculum.clear()
                st.rerun()

        master_sessions_df = load_master_sessions()
        master_curr_df = load_master_curriculum()

        if master_sessions_df.empty and master_curr_df.empty:
            st.info(
                "📭 **Your Master Google Sheet is Ready!** Generate your first monthly report on Tab 1 "
                "to automatically populate historical session logs, comment intentions, and curriculum progress here."
            )
        else:
            total_schools_synced = master_sessions_df["School_Name"].nunique() if not master_sessions_df.empty else 0
            conducted_master = (
                master_sessions_df[master_sessions_df["Status"] == "Conducted"]
                if not master_sessions_df.empty
                else pd.DataFrame()
            )
            total_conducted_master = len(conducted_master)
            unique_activities_master = (
                conducted_master[conducted_master["Activity_Performed"].astype(str).str.strip() != ""]["Activity_Performed"].nunique()
                if not conducted_master.empty
                else 0
            )
            ptm_stars_count = (
                int((conducted_master["Comment_Intention"] == "High Engagement Win").sum())
                if not conducted_master.empty and "Comment_Intention" in conducted_master.columns
                else 0
            )

            render_animated_kpi_cards(
                cards=[
                    {
                        "label": "Schools in Master DB",
                        "value": int(total_schools_synced),
                        "accent": "sky",
                        "icon": "layers",
                    },
                    {
                        "label": "Total Conducted Sessions",
                        "value": int(total_conducted_master),
                        "accent": "indigo",
                        "icon": "calendar",
                    },
                    {
                        "label": "Distinct Activities Tracked",
                        "value": int(unique_activities_master),
                        "accent": "orange",
                        "icon": "sparkles",
                    },
                    {
                        "label": "PTM Showcase Star Sessions",
                        "value": int(ptm_stars_count),
                        "accent": "emerald",
                        "icon": "ring",
                    },
                ],
                show_formula_bar=False,
                height=134,
            )

            adv_mode1, adv_mode2 = st.tabs([
                "🧪 Pre-Class Activity Execution Brief",
                "🏫 School Catch-Up & Pacing Roadmap",
            ])

            # ── MODE 1: PRE-CLASS EXECUTION BRIEF ──
            with adv_mode1:
                with st.container(border=True):
                    st.markdown("#### Prepare Before Walking Into Class")
                    if conducted_master.empty:
                        st.caption("No conducted activities recorded in the Master Sheet yet.")
                    else:
                        valid_acts = conducted_master[
                            conducted_master["Activity_Performed"].astype(str).str.strip() != ""
                        ].copy()
                        valid_acts["Grade"] = valid_acts["Grade"].astype(str).str.strip()
                        valid_acts["Activity_Performed"] = valid_acts["Activity_Performed"].astype(str).str.strip()

                        sel_c1, sel_c2 = st.columns([1, 2])
                        avail_grades = sorted(
                            [g for g in valid_acts["Grade"].unique() if g in ROMAN_GRADES],
                            key=lambda x: ROMAN_GRADES.index(x),
                        )
                        grade_filter_opts = ["All Grades"] + avail_grades
                        with sel_c1:
                            chosen_grade = st.selectbox("Filter by Grade", grade_filter_opts)

                        filtered_acts = (
                            valid_acts
                            if chosen_grade == "All Grades"
                            else valid_acts[valid_acts["Grade"] == chosen_grade]
                        )
                        activity_choices = sorted(filtered_acts["Activity_Performed"].unique())
                        with sel_c2:
                            chosen_activity = st.selectbox("Select Upcoming Activity", activity_choices)

                        if chosen_activity:
                            act_rows = filtered_acts[filtered_acts["Activity_Performed"] == chosen_activity]
                            schools_ran = act_rows["School_Name"].nunique()
                            sessions_ran = len(act_rows)
                            sub_mod_lbl = (
                                act_rows["Sub_Module"].dropna().astype(str).mode().iloc[0]
                                if not act_rows["Sub_Module"].dropna().empty
                                else "—"
                            )
                            mod_lbl = (
                                act_rows["Module"].dropna().astype(str).mode().iloc[0]
                                if not act_rows["Module"].dropna().empty
                                else "—"
                            )
                            stu_nums = pd.to_numeric(act_rows["Students_Count"], errors="coerce").dropna()
                            stu_nums = stu_nums[stu_nums > 0]
                            avg_students = round(float(stu_nums.mean())) if not stu_nums.empty else 0

                            b1, b2, b3, b4 = st.columns(4)
                            b1.metric("Schools Executed", schools_ran)
                            b2.metric("Total Sessions Logged", sessions_ran)
                            b3.metric("Avg. Class Size", avg_students if avg_students > 0 else "—")
                            b4.metric("Module / Sub-Module", f"{sub_mod_lbl}")

                            intent_series = act_rows["Comment_Intention"].astype(str).tolist()
                            pitfall_intents = [
                                ic for ic in intent_series
                                if ic in {
                                    "Hardware / Kit Bottleneck",
                                    "Time / Pacing Crunch",
                                    "Concept Difficulty",
                                    "Infrastructure / Lab Issue",
                                }
                            ]
                            pitfall_counts = Counter(pitfall_intents)

                            advice_col1, advice_col2 = st.columns(2)
                            with advice_col1:
                                st.markdown("##### ⚠️ Watch-Outs & Pre-Class Prep Tips")
                                if pitfall_counts:
                                    for p_cat, p_cnt in pitfall_counts.most_common():
                                        sample_signals = act_rows[act_rows["Comment_Intention"] == p_cat]["Execution_Signal"].dropna().unique().tolist()
                                        sample_negs = list(dict.fromkeys(
                                            re.sub(r"\s+", " ", x.strip())
                                            for x in act_rows[act_rows["Comment_Intention"] == p_cat]["Negative_Feedback"].astype(str).tolist()
                                            if x.strip() and x.strip().lower() != "nan"
                                        ))
                                        sig_text = sample_signals[0] if sample_signals else ""
                                        quote_text = f'<br><em>Teacher note: "{sample_negs[0]}"</em>' if sample_negs else ""
                                        st.markdown(
                                            f"""
                                            <div class="advisor-card">
                                            <strong>{p_cat}</strong> (reported {p_cnt} time(s))<br>
                                            {sig_text}{quote_text}
                                            </div>
                                            """,
                                            unsafe_allow_html=True,
                                        )
                                else:
                                    st.success(
                                        f"✅ **Smooth Track Record:** Across {sessions_ran} logged session(s) in "
                                        f"**{mod_lbl} ({sub_mod_lbl})**, teachers reported zero hardware, timing, or concept blockers."
                                    )

                            with advice_col2:
                                st.markdown("##### 🌟 What Worked Well in Classrooms")
                                note_counts: Counter[tuple[str, str, str]] = Counter()
                                for _, r in act_rows.iterrows():
                                    pos_txt = str(r["Positive_Feedback"]).strip()
                                    if pos_txt and pos_txt.lower() not in {"nan", "none", "-", "good", "ok"}:
                                        norm_key = (
                                            str(r["School_Name"]).strip(),
                                            str(r["Grade"]).strip(),
                                            re.sub(r"\s+", " ", pos_txt),
                                        )
                                        note_counts[norm_key] += 1

                                if note_counts:
                                    for (sch_n, grd_n, pos_n), repeat_cnt in list(note_counts.items())[:5]:
                                        sec_badge = f" · <em>{repeat_cnt} sections</em>" if repeat_cnt > 1 else ""
                                        st.markdown(
                                            f"""
                                            <div class="info-card">
                                            <strong>{sch_n} (Grade {grd_n}{sec_badge}):</strong> "{pos_n}"
                                            </div>
                                            """,
                                            unsafe_allow_html=True,
                                        )
                                else:
                                    st.caption("No detailed positive reflections logged for this activity yet.")

            # ── MODE 2: SCHOOL CATCH-UP & PACING ROADMAP ──
            with adv_mode2:
                with st.container(border=True):
                    st.markdown("#### School-Specific Next-Month Priorities & Catch-Up Plan")
                    if master_curr_df.empty and master_sessions_df.empty:
                        st.caption("Sync at least one school workbook to generate catch-up recommendations.")
                    else:
                        schools_avail = sorted(
                            set(
                                (master_curr_df["School_Name"].dropna().astype(str).tolist() if not master_curr_df.empty else [])
                                + (master_sessions_df["School_Name"].dropna().astype(str).tolist() if not master_sessions_df.empty else [])
                            )
                        )
                        default_sch_idx = 0
                        if "generated_report" in st.session_state:
                            last_sch = st.session_state["generated_report"].get("school_name", "")
                            if last_sch in schools_avail:
                                default_sch_idx = schools_avail.index(last_sch)

                        sc1, sc2 = st.columns([2, 1])
                        with sc1:
                            target_school = st.selectbox("Select School", schools_avail, index=default_sch_idx)

                        ay_avail = sorted(
                            set(
                                (master_curr_df[master_curr_df["School_Name"] == target_school]["Academic_Year"].dropna().astype(str).tolist() if not master_curr_df.empty else [])
                                + (master_sessions_df[master_sessions_df["School_Name"] == target_school]["Academic_Year"].dropna().astype(str).tolist() if not master_sessions_df.empty else [])
                            )
                        )
                        with sc2:
                            target_ay = st.selectbox("Academic Year", ay_avail if ay_avail else ["2026-27"])

                        sch_curr = (
                            master_curr_df[
                                (master_curr_df["School_Name"] == target_school)
                                & (master_curr_df["Academic_Year"] == target_ay)
                            ].copy()
                            if not master_curr_df.empty
                            else pd.DataFrame()
                        )
                        sch_sess = (
                            master_sessions_df[
                                (master_sessions_df["School_Name"] == target_school)
                                & (master_sessions_df["Academic_Year"] == target_ay)
                            ].copy()
                            if not master_sessions_df.empty
                            else pd.DataFrame()
                        )

                        if not sch_curr.empty:
                            total_lessons = len(sch_curr)
                            done_lessons = int((sch_curr["Is_Completed"].astype(str).str.upper() == "YES").sum())
                            pending_df = sch_curr[sch_curr["Is_Completed"].astype(str).str.upper() != "YES"].copy()
                            disrupted_count = (
                                int(sch_sess["Status"].isin(["No-Show", "Holiday / Exam Block"]).sum())
                                if not sch_sess.empty
                                else 0
                            )

                            p1, p2, p3 = st.columns(3)
                            p1.metric("Curriculum Completed", f"{done_lessons} / {total_lessons} lessons")
                            p2.metric("Pending Lessons to Schedule", len(pending_df))
                            p3.metric("No-Shows / Holiday Blocks", disrupted_count)

                            if disrupted_count > 0:
                                st.warning(
                                    f"📅 **Pacing Recommendation:** **{target_school}** logged **{disrupted_count}** "
                                    "No-Show / Holiday row(s) this session. Consider pairing a **Conceptual** activity "
                                    "with a short **Life Skills** activity in a 60-minute block to recover lost lab periods."
                                )

                            if not pending_df.empty:
                                st.markdown("##### 📋 Recommended Next Activities to Execute (Pending in Curriculum)")
                                pending_df["_g_sort"] = pending_df["Grade"].apply(
                                    lambda g: ROMAN_GRADES.index(str(g).strip()) if str(g).strip() in ROMAN_GRADES else 99
                                )
                                pending_sorted = pending_df.sort_values(["_g_sort", "Sub_Module", "Lesson_Plan"])
                                display_pending = pending_sorted[["Grade", "Module", "Sub_Module", "Lesson_Plan"]].rename(
                                    columns={
                                        "Sub_Module": "Sub Module",
                                        "Lesson_Plan": "Recommended Next Activity",
                                    }
                                )
                                st.dataframe(display_pending, use_container_width=True, hide_index=True)
                            else:
                                st.success("🎉 All planned curriculum lessons for this school are marked completed!")
                        else:
                            st.info("No curriculum tab rows synced yet for this school and academic year.")

# ══════════════════════════════════════════════════════════════
# TAB 4: EDUCATOR GUIDE & SAMPLE TEMPLATE
# ══════════════════════════════════════════════════════════════
with tab_guide:
    with st.container(border=True):
        st.subheader("How to Generate Your Monthly STEAM Report (No Coding Needed)")
        st.markdown(
            """
            <div class="info-card">
            <strong>Welcome Educators!</strong> This studio automatically converts your monthly Excel tracker into an 
            official CognoSpace Executive PDF Report. Just follow these 3 simple steps:
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown(
            """
            ### 1. Check Your Excel File (`school_feedback.xlsx`)
            Before uploading, keep these four simple guidelines in mind:
- **Tab Names:** Standard naming uses **`Feedback`** for your session log tab and Roman numerals (**`I`**, **`II`**, **`III`**, **`IV`**, **`V`**, **`VI`**, **`VII`**, **`VIII`**, **`IX`**, **`X`**) for grade curriculum tabs — pre-primary classes (`Nursery`, `LKG`, `UKG`, `Mont1`–`Mont3`, `PP1`–`PP2`) are automatically grouped under **`PRE-K`**.
- **Holidays, Events & Exams (Log All Scheduled Sessions as `0`):** Never leave a date row empty or summarize a holiday/event/exam in a single row without `Class` details. Enter each individual class/period scheduled for that day and mark **`Class Conducted = 0`** so your **Monthly No-Shows** count is 100% accurate.
- **Date Format & Grade `Done` Cells:** Standard format is **`DD/MM/YYYY`** in `Feedback` and **`Done-DD/MM/YYYY`** in grade tabs — common typos like missing slashes (`05/102026`, `Done-19/082026`) are repaired automatically, while invalid dates are flagged with exact row/column locations.
- **Official Curriculum Spellings:** `Module` and `Sub Module` names must match the official CognoSpace curriculum master list (`curriculum_master.xlsx`). If any spelling mismatches or date/row errors exist, you can download a complete **Excel Error Checklist** (including a reference sheet of valid names) to fix everything at once.

            ### 2. Fill All Required Details & Upload on the First Tab
- Enter your **School Name**, **Academic Year**, **City / Location**, and **Report Date Range** (both dates within the same month).
- Upload both your **School Feedback Excel File (`.xlsx`)** and your **School Logo (`.png` / `.jpg`)** — all uploaded files are auto-saved so browser reloads won't lose your work.
- Optionally upload grade-wise classroom photos for Page 2.

            ### 3. Preview, Verify & Download
- Click **Generate & Preview Monthly Report**, inspect the Portal Intelligence and full-page preview on screen, tick the verification checkbox, and click **Download Official PDF Report**.
- Use the **📈 Live Interactive Analytics** tab to filter by date range, grade, section, or module in real time, and the **🎯 Activity Execution Advisor** tab anytime before class to view cross-school execution tips.
            """
        )

        render_kpi_help_guide(expanded=True)

        st.download_button(
            label="📄 Download Sample Excel Template (school_feedback_template.xlsx)",
            data=build_sample_excel_bytes(),
            file_name="school_feedback_template.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

# ══════════════════════════════════════════════════════════════
# TAB 5: ABOUT COGNOSPACE
# ══════════════════════════════════════════════════════════════
with tab_about:
    with st.container(border=True):
        st.subheader("About CognoSpace Experiential Learning")
        st.markdown(
            """
            <div class="info-card">
            <strong>A BITS-Pilani Alumni Initiative</strong> transforming K–12 classrooms across India through 
            <strong>360° Experiential &amp; Skill-Based Learning</strong> aligned with the 
            <strong>National Education Policy (NEP) 2020</strong>.
            </div>
            """,
            unsafe_allow_html=True,
        )

        render_animated_kpi_cards(
            cards=[
                {"label": "Partner Schools", "value": 200, "suffix": "+", "accent": "orange", "icon": "layers"},
                {"label": "Students Impacted", "value": 140, "suffix": "K+", "accent": "sky", "icon": "sparkles"},
                {"label": "Hands-On Activities", "value": 650, "suffix": "+", "accent": "indigo", "icon": "calendar"},
                {"label": "States Across India", "value": 10, "suffix": "+", "accent": "emerald", "icon": "ring"},
            ],
            show_formula_bar=False,
            height=134,
        )

        st.markdown(
            """
            **CognoSpace Experiential Learning** bridges the gap between textbook theory and real-world 
            application by setting up and operating state-of-the-art **Composite Skill &amp; STEM Labs** 
            for Grades III–IX across CBSE, ICSE, Cambridge, and State Board schools.

            ### Core Pillars of the CognoSpace Ecosystem
- **Composite Skill &amp; STEM Labs:** Turnkey, collaborative makerspaces equipped with 500+ tools, 700+ STEM kits, tablets, and AR/VR learning capabilities.
- **R&amp;D-Driven Curriculum (650+ Activities):** Multidisciplinary modules spanning **Conceptual Science &amp; Math**, **Robotics &amp; Engineering** (Mechatronics, IoT, Drones, Hydraulics, 3D Printing), **Artificial Intelligence &amp; Coding**, and **Life Skills &amp; Kaushal Bodh**.
- **Structured 5-Step Lab Pedagogy:** Every session blends *Visual Learning*, *Hands-On Prototyping*, *Guided Reflection*, *Activity Assessment*, and *At-Home Reinforcement*.
- **End-to-End Delivery &amp; Educator Support:** Dedicated trained educators, full lab maintenance, monthly academic reviews, PTM showcases, and 24×7 virtual support.
            """
        )

        about_img_dir = ROOT / "assets" / "about"
        local_about_imgs = (
            sorted(about_img_dir.glob("*.png"))
            + sorted(about_img_dir.glob("*.jpg"))
            + sorted(about_img_dir.glob("*.jpeg"))
            + sorted(about_img_dir.glob("*.webp"))
            if about_img_dir.exists()
            else []
        )

        st.markdown("### CognoSpace Labs &amp; Classrooms in Action")
        if local_about_imgs:
            img_cols = st.columns(min(3, len(local_about_imgs)))
            for idx, img_path in enumerate(local_about_imgs[:6]):
                with img_cols[idx % len(img_cols)]:
                    caption_text = img_path.stem.replace("_", " ").replace("-", " ").title()
                    st.image(str(img_path), caption=caption_text, use_container_width=True)
        else:
            st.info(
                "💡 **Tip:** Save 3–4 official photos from [cognospace.in](https://cognospace.in/) into "
                "`assets/about/` in your project folder (for example: `composite_stem_lab.jpg`, "
                "`robotics_workshop.jpg`, `ar_vr_learning.jpg`) to showcase them directly in this gallery."
            )

# ── Official CognoSpace Footer ──
st.markdown(
    """
    <div class="footer-box">
        <strong>CognoSpace Experiential Learning</strong> &nbsp;|&nbsp;
        <a href="https://cognospace.in" target="_blank">🌐 Official Website</a>
        <a href="https://www.linkedin.com/company/cognospace/home/" target="_blank">💼 LinkedIn</a>
        <a href="https://www.instagram.com/cognospace.in?knvt=ZDNlZDc0MzIxNw==" target="_blank">📸 Instagram</a>
        <a href="https://youtube.com/@cognospace?si=gRseDb90PexKFPAy" target="_blank">▶️ YouTube</a>
    </div>
    """,
    unsafe_allow_html=True,
)

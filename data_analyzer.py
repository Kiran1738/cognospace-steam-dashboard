"""
Analyse school_feedback.xlsx and build metrics for the STEAM report.
Validates Module, Sub Module, and Activity spellings dynamically against curriculum_master.xlsx.
"""

from __future__ import annotations

import difflib
import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

ROMAN_GRADES = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]
ROMAN_TO_NUM = {g: i + 1 for i, g in enumerate(ROMAN_GRADES)}

_MASTER_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}

SUB_MODULE_COLORS = [
    "#27AE60", "#F39C12", "#1E88E5", "#9C27B0",
    "#E53935", "#00ACC1", "#FF5A8A", "#8E44AD",
    "#5C6CE5", "#FF9800",
]

# Distinct colors for pie/fallback charts (avoids duplicating MODULE_COLOR_MAP colors)
MODULE_COLORS = [
    "#00ACC1", "#E91E63", "#2E7D32", "#FF5722",
    "#3F51B5", "#00897B", "#D81B60", "#558B2F",
    "#6D4C41", "#546E7A",
]

# Consistent color mapping for the 4 core modules
MODULE_COLOR_MAP = {
    "Conceptual": "#9C27B0",              # Purple
    "Robotics & Engineering": "#4169E1",  # Royal Blue
    "Technology": "#404040",              # Dark Charcoal Gray
    "Life Skills": "#FFA500",             # Orange
}

# Fallback colors for any unrecognized 5th+ module (strictly distinct from MODULE_COLOR_MAP)
FALLBACK_MODULE_COLORS = ["#00ACC1", "#E91E63", "#2E7D32", "#FF5722", "#3F51B5"]

BAR_COLORS = [
    "#7AC943", "#7AC943", "#7AC943",
    "#C9A400", "#F5A000", "#F5A000", "#F5A000", "#F5A000",
    "#4E73A8", "#4E73A8",
]

DONE_PATTERN = re.compile(r"done\s*[-_.:]?\s*(.+)", re.IGNORECASE)
PENDING_PLACEHOLDERS = {"", "nan", "nat", "none", "pending", "tbd", "na", "n/a", "-", "not done", "upcoming", "scheduled"}

# Standard school milestone entries allowed in grade curriculum tabs without triggering spelling alerts
ASSESSMENT_EXEMPTIONS = {
    "orientation", "mid year assessment", "mid-year assessment", "midterm assessment",
    "final assessment", "annual assessment", "diagnostic assessment", "ptm", "showcase",
}

ORDINAL_TO_ROMAN = {
    "1ST": "I", "FIRST": "I", "ONE": "I",
    "2ND": "II", "SECOND": "II", "TWO": "II",
    "3RD": "III", "THIRD": "III", "THREE": "III",
    "4TH": "IV", "FOURTH": "IV", "FOUR": "IV", "IIII": "IV",
    "5TH": "V", "FIFTH": "V", "FIVE": "V",
    "6TH": "VI", "SIXTH": "VI", "SIX": "VI",
    "7TH": "VII", "SEVENTH": "VII", "SEVEN": "VII",
    "8TH": "VIII", "EIGHTH": "VIII", "EIGHT": "VIII",
    "9TH": "IX", "NINTH": "IX", "NINE": "IX", "VIIII": "IX",
    "10TH": "X", "TENTH": "X", "TEN": "X",
}

FEEDBACK_SYNONYMS = {
    "feedback", "feed back", "feedbak", "fedback", "feeback",
    "session log", "sessions", "session", "daily log", "log",
    "tracker", "activity log", "delivery log", "class log",
}

HOLIDAY_KEYWORDS = (
    "holiday", "holidays", "vacation", "vacations", "break", "dussehra", "dasara",
    "diwali", "deepavali", "pongal", "sankranti", "christmas", "eid", "puja", "pooja",
    "festival", "summer break", "winter break", "term break", "leave", "closed", "bandh", "rain",
)
EXAM_KEYWORDS = (
    "exam", "exams", "examination", "test", "tests", "assessment", "midterm", "mid-term",
    "mid term", "unit test", "periodic test", "sa1", "sa2", "fa1", "fa2", "half yearly",
    "annual exam", "revision", "pre-board", "preboard", "olympiad",
)
EVENT_KEYWORDS = (
    "event", "assembly", "annual day", "sports day", "ptm", "parent teacher", "exhibition",
    "competition", "function", "celebration", "field trip", "picnic", "rehearsal", "practice",
    "workshop", "seminar", "no show", "noshow", "cancelled", "canceled", "postponed", "absent",
)

# Deep Comment Intention Rules (checked in priority order)
INTENTION_RULES: list[tuple[str, tuple[str, ...], str]] = [
    (
        "Hardware / Kit Bottleneck",
        (
            "battery", "batteries", "sensor", "motor", "wire", "wiring", "jumper", "arduino",
            "kit", "kits", "component", "components", "broken", "damaged", "faulty", "defective",
            "not working", "missing", "shortage", "insufficient", "loose connection", "breadboard",
            "led", "buzzer", "switch", "servo", "wheel", "chassis", "glue", "tool", "tools",
        ),
        "Ops Alert: Check & replenish spares/batteries before next lab",
    ),
    (
        "Time / Pacing Crunch",
        (
            "time", "short period", "less time", "insufficient time", "rushed", "incomplete",
            "could not finish", "couldn't finish", "not completed", "pending", "took long",
            "lengthy", "extended", "next class", "two periods", "2 periods", "slow", "delay",
        ),
        "Pacing Tip: Split into 2 sessions or pre-assemble base parts",
    ),
    (
        "Concept Difficulty",
        (
            "difficult", "difficulty", "hard", "complex", "confused", "confusion", "struggled",
            "trouble", "coding", "code", "syntax", "logic", "program", "programming", "circuit",
            "extra explanation", "repeat", "not clear", "unable to understand", "challenging",
        ),
        "Pedagogy Tip: Add 5-min visual demo & circuit walkthrough first",
    ),
    (
        "Infrastructure / Lab Issue",
        (
            "projector", "screen", "smartboard", "smart board", "wifi", "wi-fi", "internet",
            "network", "power", "electricity", "current", "laptop", "laptops", "computer",
            "system", "software", "app", "bluetooth", "charge", "charging", "space", "table",
        ),
        "Lab Readiness: Keep offline slides/apk ready & verify charging",
    ),
    (
        "Schedule Disruption",
        HOLIDAY_KEYWORDS + EXAM_KEYWORDS + EVENT_KEYWORDS,
        "Schedule Recovery: Plan catch-up slot to protect YTD completion",
    ),
    (
        "High Engagement Win",
        (
            "excited", "enthusiastic", "curious", "curiosity", "loved", "enjoyed", "amazing",
            "excellent", "awesome", "innovative", "creative", "teamwork", "team work",
            "collaborat", "own model", "prototype", "asked questions", "more time", "showcase",
            "ptm", "impressed", "active", "actively", "brilliant", "outstanding", "happy",
        ),
        "PTM Star: Highlight student prototypes in parent showcase",
    ),
]


def _clean_whitespace(value: Any) -> str:
    """Normalizes non-breaking spaces and repeated internal whitespace without altering spelling."""
    if value is None or pd.isna(value):
        return ""
    s = re.sub(r"\s+", " ", str(value).replace("\u00A0", " ")).strip()
    return "" if s.lower() == "nan" else s


def _typography_key(text: str) -> str:
    """
    Normalizes purely typographic punctuation (curly vs straight apostrophes,
    spaces around hyphens/colons) for lookup matching without altering letter spelling.
    """
    s = _clean_whitespace(text).lower()
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = re.sub(r"\s*[-–—]\s*", "-", s)
    s = re.sub(r"\s*:\s*", ":", s)
    return s


def _sanitize_master_label(raw: Any, is_sub_module: bool = False) -> str:
    """
    Cleans curriculum_master.xlsx labels by removing footnote asterisks ('*'),
    parenthetical instructions like '**(Select only 3 tours)', and standardizing
    minor master-sheet spacing ('Robotics &Engineering' -> 'Robotics & Engineering').
    """
    s = _clean_whitespace(raw)
    if not s:
        return ""
    s = re.sub(r"\*+\s*\([^)]*\)\s*$", "", s).strip()
    s = re.sub(r"\*+$", "", s).strip()
    s = re.sub(r"\s*&\s*", " & ", s)
    s = re.sub(r"\s+-\s+", "-", s)
    if is_sub_module and s.lower() == "data science & al":
        s = "Data Science & AI"
    return s


def load_curriculum_master(master_path: str | Path | None = None) -> dict[str, Any]:
    """
    Loads curriculum_master.xlsx (cached by file mtime for instant repeated runs)
    and returns canonical lookup maps for Modules, Sub Modules, and Activities per grade.
    """
    if master_path is None:
        master_path = Path(__file__).resolve().parent / "curriculum_master.xlsx"
    else:
        master_path = Path(master_path)

    if not master_path.exists():
        return {"loaded": False, "path": str(master_path)}

    cache_key = str(master_path.resolve())
    mtime = master_path.stat().st_mtime
    if cache_key in _MASTER_CACHE and _MASTER_CACHE[cache_key][0] == mtime:
        return _MASTER_CACHE[cache_key][1]

    xl = pd.ExcelFile(master_path)
    modules_by_key: dict[str, str] = {}
    sub_modules_by_key: dict[str, str] = {}
    activities_by_key: dict[str, str] = {}
    grade_activities_by_key: dict[str, dict[str, str]] = defaultdict(dict)

    for sheet in xl.sheet_names:
        df = pd.read_excel(xl, sheet_name=sheet)
        df.columns = [_clean_whitespace(c) for c in df.columns]

        mod_col = next((c for c in ("Module", "Domain", "MODULE", "DOMAIN") if c in df.columns), None)
        sub_col = next((c for c in ("Sub Module", "Sub Domain", "SUB MODULE", "SUB DOMAIN") if c in df.columns), None)
        act_col = next((c for c in ("Activity Name", "Topic Name", "Lesson Plan", "Activity Performed", "Topic") if c in df.columns), None)
        grd_col = next((c for c in ("Grade", "Class", "GRADE", "CLASS") if c in df.columns), None)

        if not (mod_col or sub_col or act_col):
            continue

        if mod_col:
            df[mod_col] = df[mod_col].ffill()
        if sub_col:
            df[sub_col] = df[sub_col].ffill()

        sheet_grade = normalize_grade_label(sheet)

        for _, row in df.iterrows():
            row_grade = normalize_grade_label(row[grd_col]) if grd_col and pd.notna(row[grd_col]) else sheet_grade

            if mod_col and pd.notna(row[mod_col]):
                m_clean = _sanitize_master_label(row[mod_col], is_sub_module=False)
                if m_clean:
                    modules_by_key.setdefault(_typography_key(m_clean), m_clean)

            if sub_col and pd.notna(row[sub_col]):
                sm_clean = _sanitize_master_label(row[sub_col], is_sub_module=True)
                if sm_clean:
                    sub_modules_by_key.setdefault(_typography_key(sm_clean), sm_clean)

            if act_col and pd.notna(row[act_col]):
                a_clean = _sanitize_master_label(row[act_col], is_sub_module=False)
                if a_clean:
                    t_key = _typography_key(a_clean)
                    activities_by_key.setdefault(t_key, a_clean)
                    if row_grade:
                        grade_activities_by_key[row_grade].setdefault(t_key, a_clean)

    result = {
        "loaded": True,
        "path": str(master_path),
        "modules": modules_by_key,
        "sub_modules": sub_modules_by_key,
        "activities": activities_by_key,
        "grade_activities": dict(grade_activities_by_key),
    }
    _MASTER_CACHE[cache_key] = (mtime, result)
    return result


def _suggest_closest_match(value: str, key_to_canon: dict[str, str]) -> str:
    """Finds the closest valid spelling (including acronyms like AR -> Augmented Reality) for Gate 1 alerts."""
    if not value or not key_to_canon:
        return ""

    t_val = _typography_key(value)
    alpha_only = re.sub(r"[^a-z0-9]", "", t_val)
    ranked: list[str] = []

    # 1. Exact acronym / initialism match (e.g., "AR" -> "Augmented Reality", "VR" -> "Virtual Reality")
    if 2 <= len(alpha_only) <= 6:
        for k, canon in key_to_canon.items():
            words = [w for w in re.split(r"[^a-z0-9]+", k) if w]
            initials = "".join(w[0] for w in words)
            if alpha_only == initials and canon not in ranked:
                ranked.append(canon)

    # 2. Whole-word / substring match (e.g., "Fractions" -> "How Many Parts?-Fractions")
    if len(ranked) < 2 and len(t_val) >= 3:
        for k, canon in key_to_canon.items():
            if re.search(rf"\b{re.escape(t_val)}\b", k) and canon not in ranked:
                ranked.append(canon)
                if len(ranked) >= 2:
                    break

    # 3. Fuzzy character similarity (cutoff lowered to 0.45 for better recall)
    if len(ranked) < 2:
        matches = difflib.get_close_matches(t_val, list(key_to_canon.keys()), n=2, cutoff=0.45)
        for m in matches:
            canon = key_to_canon[m]
            if canon not in ranked:
                ranked.append(canon)
                if len(ranked) >= 2:
                    break

    if not ranked:
        return ""
    suggestions = [f"**`{c}`**" for c in ranked[:2]]
    return f" — Did you mean {' or '.join(suggestions)}?"


def _col_idx_to_excel_letter(col_idx: int) -> str:
    """Converts 0-based column index (0 -> A, 3 -> D, 26 -> AA) to Excel column letters."""
    result = ""
    n = col_idx + 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        result = chr(65 + rem) + result
    return result


def classify_comment_intention(
    pos_text: str,
    neg_text: str,
    status_label: str = "Conducted",
    reason_category: str = "",
) -> tuple[str, str]:
    """
    Analyzes Positive & Negative teacher comments to extract the real underlying
    operational/pedagogical intention and an actionable execution signal.
    Returns (intention_category, execution_signal).
    """
    p = "" if not pos_text or pos_text.lower() == "nan" else pos_text.strip()
    n = "" if not neg_text or neg_text.lower() == "nan" else neg_text.strip()
    combined = f"{n} {p}".strip().lower()

    if status_label == "Holiday / Exam Block":
        if any(k in combined for k in EXAM_KEYWORDS):
            return "Schedule Disruption", "Exam Block: Expand all scheduled periods as 0 for accurate No-Show count"
        return "Schedule Disruption", "Holiday / Event Block: Expand all scheduled periods as 0 for accurate No-Show count"

    if status_label == "No-Show":
        if any(k in combined for k in HOLIDAY_KEYWORDS):
            return "Schedule Disruption", "Holiday / Festival No-Show: Confirm calendar & plan makeup if needed"
        if any(k in combined for k in EXAM_KEYWORDS):
            return "Schedule Disruption", "Exam No-Show: Schedule catch-up activity post-exams"
        if any(k in combined for k in EVENT_KEYWORDS):
            return "Schedule Disruption", "School Event: Reschedule missed section next week"
        return "Schedule Disruption", f"No-Show ({reason_category or 'Unfilled'}): Confirm with school coordinator"

    neg_low = n.lower()
    if neg_low and neg_low not in {"nil", "none", "no", "-", "na", "n/a", "nothing"}:
        for category, keywords, signal in INTENTION_RULES[:5]:
            if any(k in neg_low for k in keywords):
                return category, signal

    if combined:
        for category, keywords, signal in INTENTION_RULES:
            if any(k in combined for k in keywords):
                return category, signal

    if p and p.lower() not in {"nil", "none", "-", "na", "n/a"}:
        return "Smooth Execution", "Delivered smoothly as planned"

    return "No Remarks Logged", "Encourage teacher to log 1-line execution reflection"


def parse_flexible_date(value: Any) -> pd.Timestamp | pd.NaT:
    """
    Intelligently parses teacher-entered dates in Indian DD/MM/YYYY convention,
    auto-repairing missing slashes ('05/102026', '05102026'), dots/spaces ('05.10.26'),
    2-digit years ('5/10/26'), month names ('5th Oct 2026'), and Excel serial numbers.
    """
    if value is None or pd.isna(value):
        return pd.NaT
    if isinstance(value, pd.Timestamp):
        return value.normalize() if pd.notna(value) else pd.NaT
    if isinstance(value, datetime):
        ts = pd.Timestamp(value)
        return ts.normalize() if pd.notna(ts) else pd.NaT

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if 20000 <= value <= 80000:
            try:
                ts = pd.to_datetime(value, unit="D", origin="1899-12-30", errors="coerce")
                return ts.normalize() if pd.notna(ts) else pd.NaT
            except Exception:
                return pd.NaT
        return pd.NaT

    text = str(value).replace("\u00A0", " ").strip().strip("'\".,;:")
    if not text or text.lower() in {"nan", "nat", "none", "tbd", "na", "n/a", "-"}:
        return pd.NaT

    text_no_time = re.sub(r"\s+\d{1,2}:\d{2}(?::\d{2})?(?:\s*[AP]M)?$", "", text, flags=re.I).strip()

    m_compact = re.fullmatch(r"(\d{1,2})[/.\-\s]?(\d{2})[/.\-\s]?(\d{4})", text_no_time)
    if m_compact:
        d, m, y = int(m_compact.group(1)), int(m_compact.group(2)), int(m_compact.group(3))
        try:
            return pd.Timestamp(datetime(y, m, d)).normalize()
        except ValueError:
            pass

    m_sep = re.fullmatch(r"(\d{1,4})[/.\-\s]+(\d{1,2})[/.\-\s]+(\d{1,4})", text_no_time)
    if m_sep:
        p1, p2, p3 = int(m_sep.group(1)), int(m_sep.group(2)), int(m_sep.group(3))
        if p1 > 1900:
            y, m, d = p1, p2, p3
        else:
            d, m = p1, p2
            y = p3 + 2000 if p3 < 100 else p3
        try:
            return pd.Timestamp(datetime(y, m, d)).normalize()
        except ValueError:
            return pd.NaT

    cleaned_words = re.sub(r"\b(\d{1,2})(?:st|nd|rd|th)\b", r"\1", text_no_time, flags=re.I)
    parsed = pd.to_datetime(cleaned_words, dayfirst=True, errors="coerce")
    if pd.notna(parsed):
        return parsed.normalize()

    return pd.NaT


def parse_date_range(value: Any) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    """
    Detects 'From Date - To Date' strings entered by teachers for long holidays or exams
    (e.g., '10/10/2026 - 20/10/2026', '12/11/2026 to 15/11/2026', '01.10.26 – 05.10.26').
    Returns (start_ts, end_ts) if valid, else None.
    """
    if value is None or isinstance(value, (datetime, pd.Timestamp, int, float)):
        return None
    text = str(value).replace("\u00A0", " ").strip()
    if not text:
        return None

    m = re.fullmatch(
        r"(.+?)\s*(?:-|–|—|\bto\b|\btill\b|\buntil\b|\bthrough\b)\s*(.+)",
        text,
        flags=re.IGNORECASE,
    )
    if not m:
        return None

    left_raw, right_raw = m.group(1).strip(), m.group(2).strip()
    if len(left_raw) < 4 or len(right_raw) < 4:
        return None

    start_ts = parse_flexible_date(left_raw)
    end_ts = parse_flexible_date(right_raw)
    if pd.notna(start_ts) and pd.notna(end_ts) and start_ts <= end_ts:
        return start_ts, end_ts
    return None


def _classify_reason_label(combined_text: str, is_blank_row: bool) -> str:
    low = combined_text.lower()
    if any(k in low for k in HOLIDAY_KEYWORDS):
        return "Holiday / Vacation"
    if any(k in low for k in EXAM_KEYWORDS):
        return "Exams / Assessment"
    if any(k in low for k in EVENT_KEYWORDS):
        return "School Event / Assembly"
    if is_blank_row:
        return "Blank Row (Date Only)"
    return "Other / Unspecified"


def normalize_grade_label(value: Any) -> str:
    """
    Convert any grade representation ('3', 'Grade 3', 'Class IV', 'Std 5', '3rd', 'IIII')
    into canonical Roman numerals ('I'..'X'). Returns '' if not a valid grade 1-10.
    """
    if value is None or pd.isna(value):
        return ""
    raw = re.sub(r"\s+", " ", str(value).replace("\u00A0", " ")).strip().upper()
    if not raw or raw == "NAN":
        return ""

    stripped = re.sub(
        r"^(?:GRADE|GRAD|GRD|GR|CLASS|CLAS|CLS|CL|STANDARD|STD|YEAR|YR)\s*[-_.:#]?\s*",
        "",
        raw,
    ).strip()
    stripped_no_sec = re.sub(r"\s*[-_]\s*[A-Z]$", "", stripped).strip()

    for candidate in (stripped, stripped_no_sec):
        if candidate in ROMAN_GRADES:
            return candidate
        if candidate in ROMAN_TO_NUM:
            return candidate
        if candidate.isdigit() and 1 <= int(candidate) <= 10:
            return ROMAN_GRADES[int(candidate) - 1]
        if candidate in ORDINAL_TO_ROMAN:
            return ORDINAL_TO_ROMAN[candidate]

    return ""


def find_feedback_sheet_name(xl: pd.ExcelFile, preferred: str = "Feedback") -> str | None:
    """
    Locate the Feedback sheet even if renamed with typos, spaces, synonyms,
    or default 'Sheet1' by inspecting column headers.
    """
    sheet_names = [str(s) for s in xl.sheet_names]
    if preferred in sheet_names:
        return preferred

    for s in sheet_names:
        cleaned = re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()
        if cleaned == preferred.lower() or cleaned in FEEDBACK_SYNONYMS:
            return s

    for s in sheet_names:
        if normalize_grade_label(s):
            continue
        try:
            sample = pd.read_excel(xl, sheet_name=s, nrows=2)
            cols = {str(c).strip().lower() for c in sample.columns}
            if "date" in cols and ("class" in cols or "grade" in cols):
                return s
        except Exception:
            continue

    return None


def _grade_sort_key(grade: str) -> int:
    g = str(grade).strip().upper()
    return ROMAN_TO_NUM.get(g, 999)


def _grade_to_number(grade: str) -> str:
    """Convert Roman grade label to Arabic numeral for display."""
    g = str(grade).strip().upper()
    return str(ROMAN_TO_NUM.get(g, g))


def _format_grade_range(grades: list[dict[str, Any]]) -> str:
    """Format grade span as Arabic numerals, e.g. '2-9'."""
    if not grades:
        return "—"
    if len(grades) == 1:
        return _grade_to_number(grades[0]["grade"])
    return f"{_grade_to_number(grades[0]['grade'])}-{_grade_to_number(grades[-1]['grade'])}"


def _covered_sub_modules_for_grade(
    grade: str,
    lessons: list[dict[str, Any]],
    activities_df: pd.DataFrame,
) -> str:
    """Sub Modules actually delivered for a grade — not the full curriculum list."""
    sub_modules: set[str] = set()

    grade_acts = activities_df[activities_df["Class"] == grade]
    for sub_module in grade_acts["Sub Module"].tolist():
        normalized = _clean_whitespace(sub_module)
        if normalized:
            sub_modules.add(normalized)

    if not sub_modules:
        for lesson in lessons:
            sub_domain = _clean_whitespace(lesson.get("sub_domain", ""))
            if not sub_domain:
                continue
            if any(_parse_done_date(status) is not None for status in lesson.get("sections", {}).values()):
                sub_modules.add(sub_domain)

    return ", ".join(sorted(sub_modules)) if sub_modules else "—"


def _normalize_grade(grade: Any) -> str:
    return normalize_grade_label(grade)


def _find_column(df: pd.DataFrame, *candidates: str) -> str | None:
    for c in candidates:
        if c in df.columns:
            return c
    return None


def _normalize_activity(activity: Any) -> str:
    if pd.isna(activity):
        return ""
    return _typography_key(str(activity))


def _activity_dedupe_key(row: pd.Series) -> tuple[str, str]:
    """Unique activity per grade: same lesson across sections counts once."""
    grade = str(row.get("Class", "")).strip().upper()
    activity = _normalize_activity(row.get("Activity Performed", ""))
    if activity:
        return grade, activity
    domain = _clean_whitespace(row.get("Sub Module", ""))
    return grade, _typography_key(domain)


def _dedupe_activities(df: pd.DataFrame) -> pd.DataFrame:
    """Drop section-level duplicates; keep earliest dated row per grade+activity."""
    if df.empty:
        return df.copy()

    work = df.copy()
    work["_activity_key"] = work.apply(_activity_dedupe_key, axis=1)
    work = work.sort_values("Date", na_position="last")
    deduped = work.drop_duplicates(subset=["_activity_key"], keep="first")
    return deduped.drop(columns=["_activity_key"])


def _darken_color(hex_color: str) -> str:
    """Darken a hex color by reducing each component by ~30%"""
    hex_color = hex_color.lstrip("#")
    r = int(hex_color[0:2], 16)
    g = int(hex_color[2:4], 16)
    b = int(hex_color[4:6], 16)
    r = max(0, int(r * 0.7))
    g = max(0, int(g * 0.7))
    b = max(0, int(b * 0.7))
    return f"#{r:02x}{g:02x}{b:02x}"


def _parse_done_date(value: str) -> datetime | None:
    match = DONE_PATTERN.search(str(value))
    if not match:
        return None
    ts = parse_flexible_date(match.group(1))
    return ts.to_pydatetime() if pd.notna(ts) else None


def _percentages(
    counts: dict[str, int], total: int, colors: list[str] = SUB_MODULE_COLORS, max_items: int = 8
) -> list[dict[str, Any]]:
    if total <= 0:
        return []

    sorted_items = sorted(counts.items(), key=lambda x: (-x[1], x[0]))

    if len(sorted_items) > max_items:
        top_items = sorted_items[:max_items - 1]
        other_count = sum(count for _, count in sorted_items[max_items - 1:])
        top_items.append(("Others", other_count))
        items = top_items
    else:
        items = sorted_items

    result = []
    used = 0
    for idx, (name, count) in enumerate(items):
        pct = round((count / total) * 100)
        if idx == len(items) - 1:
            pct = max(0, 100 - used)
        used += pct

        color = "#B0BEC5" if name == "Others" else colors[idx % len(colors)]

        result.append({
            "name": name,
            "count": count,
            "percent": pct,
            "color": color,
        })
    return result


def _conic_gradient(segments: list[dict[str, Any]]) -> str:
    if not segments:
        return "conic-gradient(#E8EEF7 0deg 360deg)"
    parts = []
    start = 0.0
    for seg in segments:
        end = start + (seg["percent"] * 3.6)
        parts.append(f"{seg['color']} {start:.1f}deg {end:.1f}deg")
        start = end
    if start < 360:
        parts.append(f"#E8EEF7 {start:.1f}deg 360deg")
    return f"conic-gradient({', '.join(parts)})"


class SteamDataAnalyzer:
    def __init__(self, excel_path: str | Path, config: dict[str, Any] | None = None):
        self.excel_path = Path(excel_path)
        self.config = config or {}
        self.grade_sheets = self.config.get("grade_sheets", ROMAN_GRADES)
        self.feedback_sheet = self.config.get("feedback_sheet", "Feedback")
        self.date_from = self.config.get("date_from", "")
        self.date_to = self.config.get("date_to", "")
        self.academic_year_start_month = int(self.config.get("academic_year_start_month", 4))
        if not 1 <= self.academic_year_start_month <= 12:
            raise ValueError("academic_year_start_month must be between 1 and 12")

        master_file = self.config.get("curriculum_master_file")
        self.master_catalog = load_curriculum_master(master_file)
        self._suggestion_cache: dict[tuple[str, str, str], str] = {}

        self._report_start: pd.Timestamp | None = None
        self._report_end: pd.Timestamp | None = None
        self._academic_year_start: pd.Timestamp | None = None
        self._academic_months: list[tuple[int, int, str]] = []

        self._feedback: pd.DataFrame | None = None
        self._prepared_df: pd.DataFrame | None = None
        self._conducted: pd.DataFrame | None = None
        self._ytd_conducted: pd.DataFrame | None = None
        self._no_shows: pd.DataFrame | None = None
        self._activities: pd.DataFrame | None = None
        self._ytd_activities: pd.DataFrame | None = None
        self._grade_data: dict[str, list[dict[str, Any]]] = {}
        self.has_feedback_module_col: bool = False
        self.invalid_date_count: int = 0
        self.invalid_date_details: list[str] = []
        self.invalid_grade_cells: list[str] = []
        self.single_row_closure_alerts: list[str] = []
        self.spelling_errors: list[str] = []
        self.auto_healed_dates: list[str] = []
        self.portal_insights: dict[str, Any] = {}
        self._all_holiday_blocks: list[dict[str, Any]] = []

    def _cached_suggestion(self, field_type: str, grade: str, cleaned: str, pool: dict[str, str]) -> str:
        cache_k = (field_type, grade, _typography_key(cleaned))
        if cache_k not in self._suggestion_cache:
            self._suggestion_cache[cache_k] = _suggest_closest_match(cleaned, pool)
        return self._suggestion_cache[cache_k]

    def _validate_and_canon_label(
        self,
        raw_val: Any,
        field_type: str,
        location_label: str,
        grade: str = "",
    ) -> str:
        """
        Validates Module, Sub Module, or Activity against curriculum_master.xlsx.
        Ignores casing, extra whitespace, and typographic punctuation (curly quotes, hyphen spacing);
        raises a Gate 1 spelling alert if actual letter spelling differs.
        """
        cleaned = _clean_whitespace(raw_val)
        if not cleaned or not self.master_catalog.get("loaded"):
            return cleaned

        t_key = _typography_key(cleaned)
        if field_type == "Activity" and t_key in ASSESSMENT_EXEMPTIONS:
            return cleaned

        if field_type == "Module":
            lookup = self.master_catalog["modules"]
            if t_key in lookup:
                return lookup[t_key]
            suggestion = self._cached_suggestion("Module", "", cleaned, lookup)
            self.spelling_errors.append(
                f"{location_label} (`Module`): found **`{cleaned}`**{suggestion}"
            )
            return cleaned

        if field_type == "Sub Module":
            lookup = self.master_catalog["sub_modules"]
            if t_key in lookup:
                return lookup[t_key]
            suggestion = self._cached_suggestion("Sub Module", "", cleaned, lookup)
            self.spelling_errors.append(
                f"{location_label} (`Sub Module`): found **`{cleaned}`**{suggestion}"
            )
            return cleaned

        if field_type == "Activity":
            all_acts = self.master_catalog["activities"]
            return all_acts.get(t_key, cleaned)
            if t_key in all_acts:
                return all_acts[t_key]
            grade_pool = self.master_catalog.get("grade_activities", {}).get(grade, {})
            suggestion = self._cached_suggestion("Activity", grade, cleaned, grade_pool) or self._cached_suggestion(
                "Activity", "ALL", cleaned, all_acts
            )
            self.spelling_errors.append(
                f"{location_label} (`Activity`): found **`{cleaned}`**{suggestion}"
            )
            return cleaned

        return cleaned

    def _parse_config_date(self, value: str, label: str) -> pd.Timestamp | None:
        if not value:
            return None
        ts = parse_flexible_date(value)
        if pd.isna(ts):
            raise ValueError(f"Invalid {label}: {value!r}")
        return ts

    def _set_reporting_periods(self) -> None:
        self._report_start = self._parse_config_date(self.date_from, "date_from")
        self._report_end = self._parse_config_date(self.date_to, "date_to")
        if self._report_start is None or self._report_end is None:
            raise ValueError("date_from and date_to are required for report generation")
        if self._report_start > self._report_end:
            raise ValueError("date_from must be on or before date_to")

        year = self._report_end.year
        if self._report_end.month < self.academic_year_start_month:
            year -= 1
        self._academic_year_start = pd.Timestamp(year=year, month=self.academic_year_start_month, day=1)

        self._academic_months = []
        for offset in range(12):
            month_index = self.academic_year_start_month - 1 + offset
            month_year = self._academic_year_start.year + month_index // 12
            month = month_index % 12 + 1
            label = pd.Timestamp(year=month_year, month=month, day=1).strftime("%b")
            self._academic_months.append((month_year, month, label))

    @property
    def academic_month_labels(self) -> list[str]:
        return [label for _, _, label in self._academic_months]

    @property
    def academic_year_start(self) -> pd.Timestamp:
        if self._academic_year_start is None:
            self._set_reporting_periods()
        return self._academic_year_start

    def _apply_date_filter(self, df: pd.DataFrame, from_date: bool = True, to_date: bool = True) -> pd.DataFrame:
        if df.empty or "Date" not in df.columns:
            return df.copy()
        
        filtered = df.copy()
        
        if from_date and self.date_from:
            from_dt = parse_flexible_date(self.date_from)
            if pd.notna(from_dt):
                filtered = filtered[filtered["Date"] >= from_dt]
        
        if to_date and self.date_to:
            to_dt = parse_flexible_date(self.date_to)
            if pd.notna(to_dt):
                filtered = filtered[filtered["Date"] <= to_dt]
        
        return filtered

    def load(self) -> None:
        if not self.excel_path.exists():
            raise FileNotFoundError(f"Excel file not found: {self.excel_path}")

        self.spelling_errors = []
        xl = pd.ExcelFile(self.excel_path)
        resolved_fb = find_feedback_sheet_name(xl, self.feedback_sheet)
        if resolved_fb is None:
            raise ValueError(
                f"Could not locate the Feedback session log tab in '{self.excel_path.name}'."
            )
        self.feedback_sheet = resolved_fb

        self._feedback = pd.read_excel(
            xl,
            sheet_name=self.feedback_sheet,
        )
        self._prepare_feedback()
        self._parse_grade_sheets(xl)

    def _prepare_feedback(self) -> None:
        df = self._feedback.copy()
        df.columns = [str(c).strip() for c in df.columns]

        class_col = _find_column(df, "Class", "Grade", "CLASS", "GRADE")
        if class_col is None:
            raise KeyError("Feedback sheet must contain a 'Class' (or 'Grade') column.")
        if class_col != "Class":
            df = df.rename(columns={class_col: "Class"})
        df["Class"] = df["Class"].apply(_normalize_grade)

        sub_module_col = _find_column(df, "Sub Module", "Sub Domain")
        if sub_module_col is None:
            raise KeyError(
                "Feedback sheet must contain a 'Sub Module' (or legacy 'Sub Domain') column."
            )
        if sub_module_col != "Sub Module":
            df = df.rename(columns={sub_module_col: "Sub Module"})
        df["Sub Module"] = df["Sub Module"].apply(_clean_whitespace)

        self.has_feedback_module_col = "Module" in df.columns
        if self.has_feedback_module_col:
            df["Module"] = df["Module"].apply(_clean_whitespace)

        pos_col = _find_column(df, "Positive Feedback and Comments", "Positive Feedback", "Comments", "Remarks")
        neg_col = _find_column(df, "Negative Feedback and Comments", "Negative Feedback", "Concerns")
        cond_col = _find_column(df, "Class Conducted (1=YES, 0=NO)", "Class Conducted", "Conducted")
        if cond_col is None:
            raise KeyError("Feedback sheet must contain a 'Class Conducted (1=YES, 0=NO)' column.")

        self._set_reporting_periods()

        raw_dates = df["Date"].copy()
        parsed_dates: list[pd.Timestamp | pd.NaT] = []
        holiday_blocks: list[dict[str, Any]] = []
        self._all_holiday_blocks = []
        is_holiday_range_row: list[bool] = []

        self.auto_healed_dates = []
        self.invalid_date_count = 0
        self.invalid_date_details = []

        for idx in df.index:
            raw_val = raw_dates.loc[idx]
            pos_txt = str(df.loc[idx, pos_col]).strip() if pos_col and pd.notna(df.loc[idx, pos_col]) else ""
            neg_txt = str(df.loc[idx, neg_col]).strip() if neg_col and pd.notna(df.loc[idx, neg_col]) else ""
            act_txt = str(df.loc[idx, "Activity Performed"]).strip() if "Activity Performed" in df.columns and pd.notna(df.loc[idx, "Activity Performed"]) else ""
            combined_txt = " | ".join(p for p in (pos_txt, neg_txt, act_txt) if p and p.lower() != "nan")

            date_rng = parse_date_range(raw_val)
            if date_rng is not None:
                rng_start, rng_end = date_rng
                parsed_dates.append(pd.NaT)
                is_holiday_range_row.append(True)
                cat_lbl = _classify_reason_label(combined_txt, is_blank_row=False)
                intent_cat, exec_sig = classify_comment_intention(
                    pos_txt, neg_txt, status_label="Holiday / Exam Block", reason_category=cat_lbl
                )
                blk_item = {
                    "row": int(idx) + 2,
                    "date_range": f"{rng_start.strftime('%d/%m/%Y')} – {rng_end.strftime('%d/%m/%Y')}",
                    "days": int((rng_end - rng_start).days) + 1,
                    "category": cat_lbl,
                    "note": combined_txt or "Long Holiday / Exam Block",
                    "grade": str(df.loc[idx, "Class"]) if str(df.loc[idx, "Class"]).strip() else "All",
                    "pos_text": pos_txt if pos_txt.lower() != "nan" else "",
                    "neg_text": neg_txt if neg_txt.lower() != "nan" else "",
                    "intention": intent_cat,
                    "signal": exec_sig,
                    "in_report_window": bool(rng_end >= self._report_start and rng_start <= self._report_end),
                }
                self._all_holiday_blocks.append(blk_item)
                if blk_item["in_report_window"]:
                    holiday_blocks.append({
                        "Row": blk_item["row"],
                        "Date / Range": blk_item["date_range"],
                        "Days": blk_item["days"],
                        "Category": blk_item["category"],
                        "Note": blk_item["note"],
                    })
                continue

            is_holiday_range_row.append(False)
            ts = parse_flexible_date(raw_val)
            parsed_dates.append(ts)

            if isinstance(raw_val, str) and pd.notna(ts):
                raw_clean = raw_val.strip()
                canonical_str = ts.strftime("%d/%m/%Y")
                if raw_clean and raw_clean != canonical_str and not re.fullmatch(r"\d{4}-\d{2}-\d{2}(?:\s+00:00:00)?", raw_clean):
                    self.auto_healed_dates.append(f"`{self.feedback_sheet}` Row {int(idx) + 2} (`{raw_clean}` → `{canonical_str}`)")
            elif pd.notna(raw_val) and str(raw_val).strip() and str(raw_val).strip().lower() != "nan" and pd.isna(ts):
                self.invalid_date_count += 1
                self.invalid_date_details.append(f"`{self.feedback_sheet}` Sheet → Row {int(idx) + 2} (`{str(raw_val).strip()}`)")

        df["Date"] = pd.Series(parsed_dates, index=df.index)

        # Smart Conducted (1), Session No-Show (0), vs. Blank-Status Holiday/Exam Closure (None)
        resolved_status: list[int | None] = []
        row_reasons: list[str] = []
        row_intentions: list[str] = []
        row_signals: list[str] = []
        pos_clean_list: list[str] = []
        neg_clean_list: list[str] = []
        inferred_status_notes: list[str] = []

        for pos_i, idx in enumerate(df.index):
            pos_txt = str(df.loc[idx, pos_col]).strip() if pos_col and pd.notna(df.loc[idx, pos_col]) else ""
            neg_txt = str(df.loc[idx, neg_col]).strip() if neg_col and pd.notna(df.loc[idx, neg_col]) else ""
            if pos_txt.lower() == "nan":
                pos_txt = ""
            if neg_txt.lower() == "nan":
                neg_txt = ""
            pos_clean_list.append(pos_txt)
            neg_clean_list.append(neg_txt)

            if is_holiday_range_row[pos_i]:
                resolved_status.append(None)
                row_reasons.append("Holiday / Exam Range")
                ic, es = classify_comment_intention(pos_txt, neg_txt, status_label="Holiday / Exam Block")
                row_intentions.append(ic)
                row_signals.append(es)
                continue

            row_dt = df.loc[idx, "Date"]
            raw_cond = df.loc[idx, cond_col]
            cond_str = "" if pd.isna(raw_cond) else str(raw_cond).strip().upper()

            act_txt = str(df.loc[idx, "Activity Performed"]).strip() if "Activity Performed" in df.columns and pd.notna(df.loc[idx, "Activity Performed"]) else ""
            sub_txt = str(df.loc[idx, "Sub Module"]).strip()
            cls_txt = str(df.loc[idx, "Class"]).strip()
            students_val = pd.to_numeric(df.loc[idx, "Number of Students"], errors="coerce") if "Number of Students" in df.columns else 0
            has_students = pd.notna(students_val) and float(students_val) > 0

            combined_txt = " ".join(p for p in (pos_txt, neg_txt, act_txt) if p and p.lower() != "nan")
            is_blank_payload = (not act_txt or act_txt.lower() == "nan") and not sub_txt and not has_students

            # 1. Explicit Conducted (1 / YES / Y)
            if cond_str in {"1", "1.0", "YES", "Y", "TRUE", "CONDUCTED", "DONE"}:
                resolved_status.append(1)
                row_reasons.append("Conducted")
                ic, es = classify_comment_intention(pos_txt, neg_txt, status_label="Conducted")
                row_intentions.append(ic)
                row_signals.append(es)
                continue

            # 2. Explicit 0 / NO / N: ALWAYS count strictly as No-Show (never overridden by holiday/exam keywords)
            if cond_str in {"0", "0.0", "NO", "N", "FALSE", "NO SHOW", "NOSHOW", "CANCELLED"}:
                r_lbl = _classify_reason_label(combined_txt, is_blank_row=is_blank_payload)
                resolved_status.append(0)
                row_reasons.append(r_lbl)
                ic, es = classify_comment_intention(pos_txt, neg_txt, status_label="No-Show", reason_category=r_lbl)
                row_intentions.append(ic)
                row_signals.append(es)
                continue

            # 3. Blank 'Class Conducted' cell: infer safely only if Date is on or before Report End Date
            if pd.notna(row_dt) and row_dt <= self._report_end:
                low_comb = combined_txt.lower()
                is_holiday_or_exam = any(k in low_comb for k in HOLIDAY_KEYWORDS + EXAM_KEYWORDS)
                is_event_or_noshow = any(k in low_comb for k in EVENT_KEYWORDS)

                if is_holiday_or_exam:
                    reason_lbl = _classify_reason_label(combined_txt, is_blank_row=is_blank_payload)
                    resolved_status.append(None)
                    row_reasons.append(reason_lbl)
                    ic, es = classify_comment_intention(pos_txt, neg_txt, status_label="Holiday / Exam Block", reason_category=reason_lbl)
                    row_intentions.append(ic)
                    row_signals.append(es)
                    dt_fmt = row_dt.strftime("%d/%m/%Y")
                    in_win = bool(self._report_start <= row_dt <= self._report_end)
                    blk_entry = {
                        "row": int(idx) + 2,
                        "date_range": dt_fmt,
                        "days": 1,
                        "category": reason_lbl,
                        "note": combined_txt or reason_lbl,
                        "grade": cls_txt or "All",
                        "pos_text": pos_txt,
                        "neg_text": neg_txt,
                        "intention": ic,
                        "signal": es,
                        "in_report_window": in_win,
                    }
                    self._all_holiday_blocks.append(blk_entry)
                    if in_win:
                        holiday_blocks.append({
                            "Row": blk_entry["row"],
                            "Date / Range": dt_fmt,
                            "Days": 1,
                            "Category": reason_lbl,
                            "Note": blk_entry["note"],
                        })
                        inferred_status_notes.append(
                            f"Row {int(idx) + 2} ({dt_fmt}) → {reason_lbl} (blank status)"
                        )
                elif is_blank_payload or is_event_or_noshow:
                    reason_lbl = _classify_reason_label(combined_txt, is_blank_row=is_blank_payload)
                    resolved_status.append(0)
                    row_reasons.append(reason_lbl)
                    ic, es = classify_comment_intention(pos_txt, neg_txt, status_label="No-Show", reason_category=reason_lbl)
                    row_intentions.append(ic)
                    row_signals.append(es)
                    if self._report_start <= row_dt <= self._report_end:
                        inferred_status_notes.append(
                            f"Row {int(idx) + 2} ({row_dt.strftime('%d/%m/%Y')}{f', Grade {cls_txt}' if cls_txt else ''}) → No-Show ({reason_lbl})"
                        )
                elif (act_txt and act_txt.lower() != "nan") and (sub_txt or has_students):
                    resolved_status.append(1)
                    row_reasons.append("Conducted (Auto-inferred)")
                    ic, es = classify_comment_intention(pos_txt, neg_txt, status_label="Conducted")
                    row_intentions.append(ic)
                    row_signals.append(es)
                    if self._report_start <= row_dt <= self._report_end:
                        inferred_status_notes.append(
                            f"Row {int(idx) + 2} ({row_dt.strftime('%d/%m/%Y')}{f', Grade {cls_txt}' if cls_txt else ''}) → Conducted (activity & students logged)"
                        )
                else:
                    resolved_status.append(None)
                    row_reasons.append("Unscheduled / Incomplete")
                    row_intentions.append("Unscheduled")
                    row_signals.append("")
            else:
                resolved_status.append(None)
                row_reasons.append("Future / Unscheduled")
                row_intentions.append("Future")
                row_signals.append("")

        df["_resolved_conducted"] = pd.Series(resolved_status, index=df.index)
        df["_row_reason"] = pd.Series(row_reasons, index=df.index)
        df["_comment_intention"] = pd.Series(row_intentions, index=df.index)
        df["_execution_signal"] = pd.Series(row_signals, index=df.index)
        df["_pos_clean"] = pd.Series(pos_clean_list, index=df.index)
        df["_neg_clean"] = pd.Series(neg_clean_list, index=df.index)

        # ── Validate Module, Sub Module, and Activity spellings against curriculum_master.xlsx ──
        if self.master_catalog.get("loaded"):
            for idx, r in df.iterrows():
                if r["_resolved_conducted"] != 1:
                    continue
                excel_row_num = int(idx) + 2
                grd_val = str(r["Class"]).strip()
                loc_lbl = f"`{self.feedback_sheet}` Sheet → **Row {excel_row_num}**"

                if self.has_feedback_module_col and str(r["Module"]).strip():
                    df.at[idx, "Module"] = self._validate_and_canon_label(
                        r["Module"], "Module", loc_lbl, grade=grd_val
                    )
                if str(r["Sub Module"]).strip():
                    df.at[idx, "Sub Module"] = self._validate_and_canon_label(
                        r["Sub Module"], "Sub Module", loc_lbl, grade=grd_val
                    )
                if "Activity Performed" in df.columns and pd.notna(r["Activity Performed"]) and str(r["Activity Performed"]).strip():
                    df.at[idx, "Activity Performed"] = self._validate_and_canon_label(
                        r["Activity Performed"], "Activity", loc_lbl, grade=grd_val
                    )

        self._prepared_df = df

        conducted_flag = df["_resolved_conducted"] == 1

        # Monthly dataset: strictly the configured reporting month/window.
        self._conducted = self._apply_date_filter(df[conducted_flag].copy())
        raw_activities = self._apply_date_filter(df[
            conducted_flag & (df["Sub Module"] != "")
        ].copy())
        self._activities = _dedupe_activities(raw_activities)

        # YTD dataset: current academic year start through report end.
        ytd = df[conducted_flag & df["Date"].notna()].copy()
        ytd = ytd[(ytd["Date"] >= self._academic_year_start) & (ytd["Date"] <= self._report_end)]
        self._ytd_conducted = ytd
        raw_ytd_activities = ytd[ytd["Sub Module"] != ""].copy()
        self._ytd_activities = _dedupe_activities(raw_ytd_activities)

        # Monthly No-Shows (every resolved == 0 row within the reporting month)
        no_show_flag = df["_resolved_conducted"] == 0
        self._no_shows = self._apply_date_filter(df[no_show_flag].copy())

        # ── Detect incomplete Date-only rows or unexpanded whole-day '0' summary rows ──
        # Genuine 1-session days always specify 'Class' (Grade), so they are NEVER blocked.
        self.single_row_closure_alerts = []
        month_valid_df = df[df["Date"].notna() & (df["Date"] >= self._report_start) & (df["Date"] <= self._report_end)]

        for idx, r in month_valid_df.iterrows():
            if r["_resolved_conducted"] == 1:
                continue  # Conducted session

            excel_row_num = int(idx) + 2
            dt_label = r["Date"].strftime("%d/%m/%Y")
            cls_missing = not str(r["Class"]).strip()
            sec_missing = (
                ("Section" not in r)
                or pd.isna(r["Section"])
                or not str(r["Section"]).strip()
                or str(r["Section"]).strip().lower() == "nan"
            )
            time_missing = (
                ("Time" not in r)
                or pd.isna(r["Time"])
                or not str(r["Time"]).strip()
                or str(r["Time"]).strip().lower() == "nan"
            )
            raw_cond_val = "" if pd.isna(df.loc[idx, cond_col]) else str(df.loc[idx, cond_col]).strip()
            note_preview = " | ".join(x for x in (r["_pos_clean"], r["_neg_clean"]) if x)

            # Case 1: Only Date is mentioned and remaining cells of that row are empty
            if cls_missing and sec_missing and time_missing and not raw_cond_val and not note_preview:
                self.single_row_closure_alerts.append(
                    f"`{self.feedback_sheet}` Sheet → **Row {excel_row_num}** (`{dt_label}`): "
                    f"Only Date is entered while all remaining cells are empty — please complete the session details "
                    f"(or enter all scheduled sessions with `Class Conducted = 0` if it was a No-Show/Holiday)."
                )
            # Case 2: Date + '0' (or holiday/event note) entered without specifying Class/Sections
            elif cls_missing and (sec_missing or time_missing):
                reason_txt = f" — *{note_preview}*" if note_preview else " (Class/Section/Time blank)"
                self.single_row_closure_alerts.append(
                    f"`{self.feedback_sheet}` Sheet → **Row {excel_row_num}** (`{dt_label}`{reason_txt}): "
                    f"Logged without `Class` details — please add all individual sessions scheduled for that day with **`Class Conducted = 0`** for an accurate No-Show count."
                )

        for blk in self._all_holiday_blocks:
            if blk.get("in_report_window") and blk["days"] > 1:
                self.single_row_closure_alerts.append(
                    f"`{self.feedback_sheet}` Sheet → **Row {blk['row']}** (`{blk['date_range']}` — *{blk['note']}*): "
                    f"Multi-day range — please list each individual scheduled session with **`Class Conducted = 0`**."
                )

        # ── Build Web-Portal-Only Insights (Never printed in PDF) ──
        month_all = self._apply_date_filter(df[df["Date"].notna()].copy())
        no_show_reason_counts = Counter(self._no_shows["_row_reason"].tolist()) if not self._no_shows.empty else Counter()
        intention_counts = Counter(
            ic for ic in month_all["_comment_intention"].tolist()
            if ic and ic not in {"No Remarks Logged", "Future", "Unscheduled"}
        )

        no_show_records: list[dict[str, str]] = []
        if not self._no_shows.empty:
            for r_idx, r in self._no_shows.iterrows():
                note = " | ".join(x for x in (r["_pos_clean"], r["_neg_clean"]) if x) or "No remarks entered"
                no_show_records.append({
                    "Row": str(int(r_idx) + 2),
                    "Date": r["Date"].strftime("%d/%m/%Y") if pd.notna(r["Date"]) else "—",
                    "Grade": str(r["Class"]) if str(r["Class"]).strip() else "All / Unspecified",
                    "Reason": str(r["_row_reason"]),
                    "Teacher Note": note,
                })

        intention_records: list[dict[str, str]] = []
        positive_highlights: list[dict[str, str]] = []
        negative_concerns: list[dict[str, str]] = []

        for r_idx, r in month_all.iterrows():
            dt_str = r["Date"].strftime("%d/%m/%Y") if pd.notna(r["Date"]) else "—"
            grd_str = str(r["Class"]) if str(r["Class"]).strip() else "—"
            act_str = str(r["Activity Performed"]).strip() if "Activity Performed" in r and pd.notna(r["Activity Performed"]) else "—"
            p_val = str(r["_pos_clean"]).strip()
            n_val = str(r["_neg_clean"]).strip()
            ic_val = str(r["_comment_intention"])
            sig_val = str(r["_execution_signal"])

            if p_val or n_val:
                intention_records.append({
                    "Row": str(int(r_idx) + 2),
                    "Date": dt_str,
                    "Grade": grd_str,
                    "Activity": act_str,
                    "Detected Intention": ic_val,
                    "Recommended Action": sig_val,
                    "Positive Comment": p_val or "—",
                    "Negative / Concern": n_val or "—",
                })

            if p_val and p_val.lower() not in {"none", "nil", "-", "na", "n/a", "good", "ok", "yes"}:
                if not any(k in p_val.lower() for k in HOLIDAY_KEYWORDS + EXAM_KEYWORDS):
                    positive_highlights.append({
                        "Row": str(int(r_idx) + 2),
                        "Date": dt_str,
                        "Grade": grd_str,
                        "Activity": act_str,
                        "Intention": ic_val,
                        "Positive Feedback": p_val,
                    })

            if n_val and n_val.lower() not in {"none", "nil", "-", "na", "n/a", "no", "nothing"}:
                negative_concerns.append({
                    "Row": str(int(r_idx) + 2),
                    "Date": dt_str,
                    "Grade": grd_str,
                    "Activity": act_str,
                    "Detected Issue": ic_val,
                    "Action Needed": sig_val,
                    "Negative Feedback": n_val,
                })

        self.portal_insights = {
            "no_show_reason_counts": dict(no_show_reason_counts),
            "intention_counts": dict(intention_counts),
            "intention_records": intention_records,
            "no_show_records": no_show_records,
            "holiday_blocks": holiday_blocks,
            "positive_highlights": positive_highlights,
            "negative_concerns": negative_concerns,
            "inferred_status_notes": inferred_status_notes,
        }

    def build_sync_payload(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """
        Prepares deduplicatable session records and grade curriculum records
        for syncing to the Master Google Sheet (`db_sync.py`).
        """
        if self._prepared_df is None:
            self.load()

        df = self._prepared_df
        session_records: list[dict[str, Any]] = []

        for _, r in df.iterrows():
            res_cond = r["_resolved_conducted"]
            if pd.isna(res_cond) or pd.isna(r["Date"]):
                continue

            status_lbl = "Conducted" if int(res_cond) == 1 else "No-Show"
            sec_val = str(r["Section"]).strip() if "Section" in r and pd.notna(r["Section"]) else ""
            if sec_val.lower() == "nan":
                sec_val = ""
            time_val = str(r["Time"]).strip() if "Time" in r and pd.notna(r["Time"]) else ""
            if time_val.lower() == "nan":
                time_val = ""
            act_val = str(r["Activity Performed"]).strip() if "Activity Performed" in r and pd.notna(r["Activity Performed"]) else ""
            if act_val.lower() == "nan":
                act_val = ""
            mod_val = str(r["Module"]).strip() if "Module" in r and pd.notna(r["Module"]) else ""
            if mod_val.lower() == "nan":
                mod_val = ""
            stu_raw = pd.to_numeric(r["Number of Students"], errors="coerce") if "Number of Students" in r else None
            stu_val = int(stu_raw) if pd.notna(stu_raw) else 0

            session_records.append({
                "Date": r["Date"].strftime("%Y-%m-%d"),
                "Grade": str(r["Class"]).strip(),
                "Section": sec_val,
                "Time": time_val,
                "Status": status_lbl,
                "Reason_Category": str(r["_row_reason"]),
                "Students_Count": stu_val,
                "Module": mod_val,
                "Sub_Module": str(r["Sub Module"]).strip(),
                "Activity_Performed": act_val,
                "Positive_Feedback": str(r["_pos_clean"]).strip(),
                "Negative_Feedback": str(r["_neg_clean"]).strip(),
                "Comment_Intention": str(r["_comment_intention"]).strip(),
                "Execution_Signal": str(r["_execution_signal"]).strip(),
            })

        for blk in self._all_holiday_blocks:
            session_records.append({
                "Date": blk["date_range"],
                "Grade": blk["grade"],
                "Section": "",
                "Time": "",
                "Status": "Holiday / Exam Block",
                "Reason_Category": blk["category"],
                "Students_Count": 0,
                "Module": "",
                "Sub_Module": "",
                "Activity_Performed": blk["note"],
                "Positive_Feedback": blk["pos_text"],
                "Negative_Feedback": blk["neg_text"],
                "Comment_Intention": blk["intention"],
                "Execution_Signal": blk["signal"],
            })

        curriculum_records: list[dict[str, Any]] = []
        for grade, lessons in self._grade_data.items():
            for lesson in lessons:
                sections = lesson.get("sections", {})
                total_sec = len(sections)
                done_sec = sum(
                    1
                    for st_val in sections.values()
                    if (d := _parse_done_date(st_val)) is not None and pd.Timestamp(d) <= self._report_end
                )
                curriculum_records.append({
                    "Grade": grade,
                    "Module": lesson.get("module", ""),
                    "Sub_Module": lesson.get("sub_domain", ""),
                    "Lesson_Plan": lesson.get("lesson", ""),
                    "Sections_Completed": done_sec,
                    "Total_Sections": total_sec,
                    "Is_Completed": done_sec > 0,
                })

        return session_records, curriculum_records

    def _parse_grade_sheets(self, xl: pd.ExcelFile | None = None) -> None:
        if xl is None:
            xl = pd.ExcelFile(self.excel_path)

        self.invalid_grade_cells = []

        canonical_to_sheets: dict[str, list[str]] = defaultdict(list)
        for raw_sheet in xl.sheet_names:
            if str(raw_sheet) == self.feedback_sheet:
                continue
            canon = normalize_grade_label(raw_sheet)
            if canon:
                canonical_to_sheets[canon].append(str(raw_sheet))

        normalized_requested = [
            normalize_grade_label(g) or str(g).strip().upper()
            for g in self.grade_sheets
        ]

        for grade in normalized_requested:
            matching_sheets = canonical_to_sheets.get(grade, [])
            if not matching_sheets:
                self._grade_data[grade] = []
                continue

            lessons: list[dict[str, Any]] = []
            for sheet_name in matching_sheets:
                raw = pd.read_excel(xl, sheet_name=sheet_name, header=None)
                if len(raw) > 2:
                    # Forward-fill merged Module (Col A) and Sub Module (Col B) cells
                    raw.iloc[2:, 0] = raw.iloc[2:, 0].ffill()
                    raw.iloc[2:, 1] = raw.iloc[2:, 1].ffill()

                for row_idx in range(2, len(raw)):
                    row = raw.iloc[row_idx]
                    excel_row_num = row_idx + 1
                    raw_mod_val = row.iloc[0] if len(row) > 0 else ""
                    raw_sub_val = row.iloc[1] if len(row) > 1 else ""
                    raw_les_val = row.iloc[2] if len(row) > 2 else ""

                    loc_lbl = f"Grade Tab **`{sheet_name}`** → **Row {excel_row_num}**"
                    mod_canon = self._validate_and_canon_label(raw_mod_val, "Module", loc_lbl, grade=grade)
                    sub_domain = self._validate_and_canon_label(raw_sub_val, "Sub Module", loc_lbl, grade=grade)
                    lesson = self._validate_and_canon_label(raw_les_val, "Activity", loc_lbl, grade=grade)

                    if not sub_domain and not lesson:
                        continue

                    sections: dict[str, str] = {}
                    for col_idx in range(3, len(row)):
                        header = str(raw.iloc[1, col_idx]).strip() if col_idx < len(raw.columns) else ""
                        if not header or header.lower() == "nan":
                            header = f"S{col_idx - 2}"
                        val = row.iloc[col_idx]
                        if pd.isna(val):
                            continue

                        cell_str = str(val).strip()
                        if cell_str.lower() in PENDING_PLACEHOLDERS:
                            continue

                        col_letter = _col_idx_to_excel_letter(col_idx)
                        lesson_lbl = lesson or sub_domain or "Unnamed Lesson"

                        m_done = DONE_PATTERN.search(cell_str)
                        if m_done:
                            date_part = m_done.group(1).strip()
                            parsed_ts = parse_flexible_date(date_part)
                            if pd.notna(parsed_ts):
                                canonical_done = f"Done-{parsed_ts.strftime('%d/%m/%Y')}"
                                sections[header] = canonical_done
                                if cell_str != canonical_done:
                                    self.auto_healed_dates.append(
                                        f"Grade Tab `{sheet_name}` Row {excel_row_num}, Sec {header} (`{cell_str}` → `{canonical_done}`)"
                                    )
                            else:
                                self.invalid_grade_cells.append(
                                    f"Grade Tab **`{sheet_name}`** → **Row {excel_row_num}, Col {col_letter} (Section {header})** "
                                    f"[Lesson: *{lesson_lbl}*]: found `{cell_str}` — invalid date (expected `Done-DD/MM/YYYY`)"
                                )
                        else:
                            bare_ts = parse_flexible_date(cell_str)
                            if pd.notna(bare_ts):
                                canonical_done = f"Done-{bare_ts.strftime('%d/%m/%Y')}"
                                sections[header] = canonical_done
                                self.auto_healed_dates.append(
                                    f"Grade Tab `{sheet_name}` Row {excel_row_num}, Sec {header} (`{cell_str}` → `{canonical_done}`)"
                                )
                            else:
                                self.invalid_grade_cells.append(
                                    f"Grade Tab **`{sheet_name}`** → **Row {excel_row_num}, Col {col_letter} (Section {header})** "
                                    f"[Lesson: *{lesson_lbl}*]: found `{cell_str}` — missing or malformed `Done-DD/MM/YYYY`"
                                )

                    if sub_domain or lesson or sections:
                        lessons.append({
                            "module": mod_canon,
                            "sub_domain": sub_domain,
                            "lesson": lesson,
                            "sections": sections,
                        })

            self._grade_data[grade] = lessons

    @property
    def activities(self) -> pd.DataFrame:
        return self._activities

    def grades_in_data(self) -> list[str]:
        """Grades that appear in feedback (monthly or YTD) or non-empty grade sheets."""
        grades = set()
        if self._activities is not None:
            grades.update(self._activities["Class"].unique())
        if self._ytd_activities is not None:
            grades.update(self._ytd_activities["Class"].unique())
        for grade, lessons in self._grade_data.items():
            if lessons:
                grades.add(grade)
        return sorted(
            [g for g in grades if g in ROMAN_GRADES],
            key=_grade_sort_key,
        )

    def all_display_grades(self) -> list[str]:
        """Return only the active grades present in the Feedback sheet or grade tabs."""
        active = self.grades_in_data()
        return active if active else ROMAN_GRADES[:1]

    def _get_module_color(self, module_name: str, fallback_idx: int = 0) -> str:
        """Resolve module color with collision-free fallback."""
        canon = _clean_whitespace(module_name)
        if canon in MODULE_COLOR_MAP:
            return MODULE_COLOR_MAP[canon]
        return FALLBACK_MODULE_COLORS[fallback_idx % len(FALLBACK_MODULE_COLORS)]

    def compute_metrics(self) -> dict[str, Any]:
        if self._feedback is None:
            self.load()

        activities_df = self._activities
        conducted_df = self._conducted
        ytd_activities_df = self._ytd_activities
        ytd_conducted_df = self._ytd_conducted

        total_activities = len(activities_df)
        total_sessions = len(conducted_df)
        total_no_shows = len(self._no_shows) if self._no_shows is not None else 0
        total_cumulative_activities = len(ytd_activities_df)
        total_cumulative_sessions = len(ytd_conducted_df)
        display_grades = self.all_display_grades()

        # Sub Module distribution from conducted activities
        sub_module_counts = Counter(activities_df["Sub Module"].tolist())
        sub_module_segments = _percentages(dict(sub_module_counts), total_activities)
        donut_style = _conic_gradient(sub_module_segments)

        # Module distribution
        feedback_module_counts: Counter[str] = Counter()
        if self.has_feedback_module_col:
            feedback_module_counts = Counter(
                _clean_whitespace(v)
                for v in activities_df["Module"].tolist() if v
            )
        
        grade_module_data = []
        all_modules: set[str] = set()
        if self.has_feedback_module_col:
            all_modules.update(
                _clean_whitespace(v)
                for v in activities_df["Module"].tolist() if v
            )
        
        module_color_assignment: dict[str, str] = {}
        fallback_index = 0
        for module in sorted(all_modules):
            canon = _clean_whitespace(module)
            if canon in MODULE_COLOR_MAP:
                module_color_assignment[canon] = MODULE_COLOR_MAP[canon]
            else:
                module_color_assignment[canon] = FALLBACK_MODULE_COLORS[
                    fallback_index % len(FALLBACK_MODULE_COLORS)
                ]
                fallback_index += 1

        for grade in display_grades:
            grade_acts = activities_df[activities_df["Class"] == grade]
            module_counts_for_grade: Counter[str] = Counter()
            if self.has_feedback_module_col:
                module_counts_for_grade = Counter(
                    _clean_whitespace(v)
                    for v in grade_acts["Module"].tolist() if v
                )
            
            sorted_modules = sorted(
                module_counts_for_grade.keys(),
                key=lambda x: (-module_counts_for_grade[x], x),
            )
            
            grade_module_data.append({
                "grade": grade,
                "modules": [
                    {
                        "name": module,
                        "count": module_counts_for_grade[module],
                        "color": module_color_assignment.get(module, "#00ACC1"),
                    }
                    for module in sorted_modules
                ],
            })

        feedback_by_grade = activities_df.groupby("Class").size().to_dict()
        sessions_by_grade = conducted_df.groupby("Class").size().to_dict()
        feedback_by_grade_all_up_to = ytd_activities_df.groupby("Class").size().to_dict()
        sessions_by_grade_all_up_to = ytd_conducted_df.groupby("Class").size().to_dict()

        grade_rows = []
        total_planned_all = 0
        total_completed_all = 0
        total_cumulative_planned_all = 0
        total_cumulative_completed_all = 0
        monthly_activities: Counter[str] = Counter()
        monthly_sessions: Counter[str] = Counter()
        curriculum_module_counts: Counter[str] = Counter()

        for grade in display_grades:
            lessons = self._grade_data.get(grade, [])
            planned = 0
            completed = 0

            for lesson in lessons:
                planned += 1
                lesson_done = False
                for status in lesson["sections"].values():
                    done_date = _parse_done_date(status)
                    if done_date and pd.Timestamp(done_date) <= self._report_end:
                        lesson_done = True
                        break

                if lesson_done:
                    completed += 1
                    if not self.has_feedback_module_col:
                        module_name = _clean_whitespace(lesson.get("module") or "")
                        if module_name:
                            curriculum_module_counts[module_name] += 1

            completed_this_month = 0
            report_month_key = (self._report_end.year, self._report_end.month)
            for lesson in lessons:
                month_counts = {}
                for status in lesson["sections"].values():
                    done_date = _parse_done_date(status)
                    if done_date:
                        key = (done_date.year, done_date.month)
                        month_counts[key] = month_counts.get(key, 0) + 1
                if not month_counts:
                    continue
                max_count = max(month_counts.values())
                tied_months = [k for k, v in month_counts.items() if v == max_count]
                majority_month = max(tied_months)
                if majority_month == report_month_key:
                    completed_this_month += 1

            fb_acts = int(feedback_by_grade.get(grade, 0))
            fb_acts_all_up_to = int(feedback_by_grade_all_up_to.get(grade, 0))
            fb_sessions_all_up_to = int(sessions_by_grade_all_up_to.get(grade, 0))

            total_act = fb_acts if self._feedback is not None else completed
            completed_act = completed_this_month
            planned_act = planned

            completion_pct = (
                round((completed_act / planned_act) * 100)
                if planned_act > 0
                else 0
            )
            cumulative_completed_act = completed
            cumulative_planned_act = planned

            cumulative_completion_pct = (
                round((cumulative_completed_act / cumulative_planned_act) * 100)
                if cumulative_planned_act > 0
                else 0
            )

            grade_rows.append({
                "grade": grade,
                "total": total_act,
                "cumulative_total": fb_acts_all_up_to,
                "cumulative_sessions": fb_sessions_all_up_to,
                "completed": completed_act,
                "completion": min(100, completion_pct),
                "cumulative_completion": min(100, cumulative_completion_pct),
                "year_planned": planned,
                "sub_modules": _covered_sub_modules_for_grade(grade, lessons, activities_df),
            })

            total_planned_all += planned_act
            total_completed_all += completed_act
            total_cumulative_planned_all += cumulative_planned_act
            total_cumulative_completed_all += cumulative_completed_act

        active_grade_rows = [r for r in grade_rows if r["total"] > 0 or r["completed"] > 0]
        total_grades = len(active_grade_rows) if active_grade_rows else len(grade_rows)

        range_grades = active_grade_rows if active_grade_rows else grade_rows
        grades_range = _format_grade_range(range_grades)

        active_cumulative_grade_rows = [
            r for r in grade_rows if r["cumulative_total"] > 0 or r["cumulative_sessions"] > 0
        ]
        total_cumulative_grades = (
            len(active_cumulative_grade_rows) if active_cumulative_grade_rows else len(grade_rows)
        )
        cumulative_range_rows = active_cumulative_grade_rows if active_cumulative_grade_rows else grade_rows
        cumulative_grades_range = _format_grade_range(cumulative_range_rows)

        for _, row in activities_df.iterrows():
            if pd.notna(row["Date"]):
                monthly_activities[row["Date"].strftime("%b")] += 1
        for _, row in conducted_df.iterrows():
            if pd.notna(row["Date"]):
                monthly_sessions[row["Date"].strftime("%b")] += 1
                
        monthly_sessions_ytd = Counter()
        for _, row in ytd_conducted_df.iterrows():
            if pd.notna(row["Date"]):
                key = (row["Date"].year, row["Date"].month)
                monthly_sessions_ytd[key] += 1

        if total_planned_all > 0:
            completion_rate = min(100, round((total_completed_all / total_planned_all) * 100))
        elif total_sessions > 0:
            completion_rate = min(
                100,
                round((total_activities / total_sessions) * 100),
            )
        else:
            completion_rate = 0

        if total_cumulative_planned_all > 0:
            cumulative_completion_rate = min(
                100,
                round((total_cumulative_completed_all / total_cumulative_planned_all) * 100),
            )
        elif total_cumulative_sessions > 0:
            cumulative_completion_rate = min(
                100,
                round((total_cumulative_activities / total_cumulative_sessions) * 100),
            )
        else:
            cumulative_completion_rate = 0

        display_rows = grade_rows

        all_values = []
        for r in display_rows:
            all_values.append(r["total"])
            all_values.append(r["cumulative_total"])
            all_values.append(r["year_planned"])
        max_bar = max(all_values) if all_values else 1
        if max_bar > 0:
            max_bar = ((max_bar + 4) // 5) * 5
            if max_bar < 10:
                max_bar = 10

        bar_chart = []
        for idx, row in enumerate(display_rows):
            bar_chart.append({
                "grade": row["grade"],
                "value": row["total"],
                "type": "monthly",
                "height_px": max(6, round((row["total"] / max_bar) * 120)),
                "color": BAR_COLORS[idx % len(BAR_COLORS)],
            })
            bar_chart.append({
                "grade": row["grade"],
                "value": row["cumulative_total"],
                "type": "cumulative",
                "height_px": max(6, round((row["cumulative_total"] / max_bar) * 120)),
                "color": _darken_color(BAR_COLORS[idx % len(BAR_COLORS)]),
            })
            bar_chart.append({
                "grade": row["grade"],
                "value": row["year_planned"],
                "type": "planned",
                "height_px": max(6, round((row["year_planned"] / max_bar) * 120)),
                "color": "#B0BEC5",
            })

        academic_month_labels = self.academic_month_labels
        act_series = [monthly_activities.get(m, 0) for m in academic_month_labels]
        sess_series = [
            int(monthly_sessions_ytd.get((year, month), 0))
            for year, month, _label in self._academic_months
        ]

        cumulative_sess = []
        running_total = 0
        for year, month, _label in self._academic_months:
            running_total += int(monthly_sessions_ytd.get((year, month), 0))
            cumulative_sess.append(running_total)

        report_key = (self._report_end.year, self._report_end.month)
        last_month_idx = next(
            (i for i, (year, month, _label) in enumerate(self._academic_months) if (year, month) == report_key),
            len(self._academic_months) - 1,
        )
        
        avg_monthly = sum(act_series) / max(1, sum(1 for v in act_series if v > 0))
        target_series = [round(avg_monthly * 1.1) if avg_monthly else 0] * 12
        if max(act_series) > 0:
            target_series = [max(act_series) + 2] * 12

        max_line = max(max(act_series), max(sess_series), max(cumulative_sess), max(target_series), 1)
        if max_line > 0:
            max_line = max(max_line, max(cumulative_sess))
            max_line = ((max_line + 9) // 10) * 10
            if max_line < 20:
                max_line = 20

        def line_points(values: list[int]) -> str:
            n = len(values) - 1
            if n <= 0:
                return "0,100"
            pts = []
            for i, v in enumerate(values):
                x = (i / n) * 100
                y = 100 - (v / max_line) * 90
                pts.append(f"{x:.1f},{y:.1f}")
            return " ".join(pts)

        module_counts = (
            feedback_module_counts
            if self.has_feedback_module_col
            else curriculum_module_counts
        )

        total_modules = sum(module_counts.values())

        module_segments = _percentages(
            dict(module_counts),
            total_modules,
            colors=MODULE_COLORS
        )

        module_keys_list = list(module_counts.keys())
        for segment in module_segments:
            module_name = segment["name"]
            if module_name == "Others":
                continue
            canon = _clean_whitespace(module_name)
            if canon in MODULE_COLOR_MAP:
                segment["color"] = MODULE_COLOR_MAP[canon]
            else:
                idx_pos = module_keys_list.index(module_name) if module_name in module_keys_list else 0
                segment["color"] = FALLBACK_MODULE_COLORS[idx_pos % len(FALLBACK_MODULE_COLORS)]
        
        highlights = self._build_highlights(
            total_activities, total_grades, total_sessions,
            completion_rate, sub_module_counts, grade_rows,
        )
        observations = self._build_observations(sub_module_counts, grade_rows, activities_df)
        conclusion = self._build_conclusion(
            total_activities, total_grades, completion_rate, sub_module_counts,
            total_cumulative_activities, total_cumulative_sessions, cumulative_completion_rate, total_cumulative_grades,
        )

        table_totals = {
            "total": sum(r["total"] for r in display_rows),
            "completed": sum(r["completed"] for r in display_rows),
            "completion": completion_rate,
            "sub_modules": len(sub_module_counts),
        }

        monthly_kpis = {
            "grades_covered": total_grades,
            "grades_range": grades_range,
            "total_activities": total_activities,
            "total_sessions": total_sessions,
            "total_no_shows": total_no_shows,
            "completion_rate": completion_rate,
        }
        cumulative_kpis = {
            "grades_covered": total_cumulative_grades,
            "grades_range": cumulative_grades_range,
            "total_activities": total_cumulative_activities,
            "total_sessions": total_cumulative_sessions,
            "completion_rate": cumulative_completion_rate,
        }

        return {
            "kpis": monthly_kpis,
            "monthly_kpis": monthly_kpis,
            "cumulative_kpis": cumulative_kpis,
            "sub_module_segments": sub_module_segments,
            "module_segments": module_segments,
            "donut_style": donut_style,
            "bar_chart": bar_chart,
            "bar_chart_max_value": max_bar,
            "grade_rows": display_rows,
            "table_totals": table_totals,
            "reporting": {
                "report_start": self._report_start.strftime("%Y-%m-%d"),
                "report_end": self._report_end.strftime("%Y-%m-%d"),
                "academic_year_start": self._academic_year_start.strftime("%Y-%m-%d"),
                "academic_year_start_month": self.academic_year_start_month,
                "academic_month_labels": academic_month_labels,
                "invalid_date_count": getattr(self, "invalid_date_count", 0),
                "invalid_date_details": getattr(self, "invalid_date_details", []),
                "invalid_grade_cells": getattr(self, "invalid_grade_cells", []),
                "single_row_closure_alerts": getattr(self, "single_row_closure_alerts", []),
                "spelling_errors": getattr(self, "spelling_errors", []),
                "auto_healed_dates": getattr(self, "auto_healed_dates", []),
            },
            "portal_insights": self.portal_insights,
            "monthly": {
                "labels": academic_month_labels,
                "activities": act_series,
                "sessions": sess_series,
                "cumulative_sessions": cumulative_sess,
                "target": target_series,
                "max_value": max_line,
                "last_month_idx": last_month_idx,
                "activities_points": line_points(act_series),
                "sessions_points": line_points(sess_series),
                "cumulative_sessions_points": line_points(cumulative_sess),
                "target_points": line_points(target_series),
            },
            "highlights": highlights,
            "observations": observations,
            "conclusion": conclusion,
            "grade_module_data": grade_module_data,
            "module_color_assignment": module_color_assignment,
        }

    def _build_highlights(
        self, activities, grades, sessions, completion, sub_modules, grade_rows,
    ) -> list[str]:
        if sub_modules:
            max_count = max(sub_modules.values())
            top_sub_modules = [name for name, count in sub_modules.items() if count == max_count]
            top_pct = round((max_count / activities) * 100) if activities else 0
            
            if len(top_sub_modules) > 1:
                top_sub_str = ", ".join(top_sub_modules[:-1]) + " and " + top_sub_modules[-1]
            else:
                top_sub_str = top_sub_modules[0]
        else:
            top_sub_str = "STEAM"
            top_pct = 0
        
        max_activity_count = max((r["total"] for r in grade_rows), default=0)
        top_grades = [r["grade"] for r in grade_rows if r["total"] == max_activity_count]
        if len(top_grades) > 1:
            top_grades_str = "Grades " + ", ".join(top_grades[:-1]) + " and " + top_grades[-1]
        else:
            top_grades_str = f"Grade {top_grades[0]}" if top_grades else "—"

        return [
            f"{activities} hands-on STEAM activities successfully delivered across {grades} grades "
            f"with {sessions} classroom sessions recorded.",
            f"{top_sub_str} led implementation with {top_pct}% of activities, strengthening "
            f"conceptual understanding through experiential learning.",
            f"Overall program completion stands at {completion}%, reflecting consistent "
            f"execution of planned lesson delivery.",
            f"{top_grades_str} led with {max_activity_count} activities each, showing strong hands-on STEAM engagement.",
        ]

    def _build_observations(self, sub_modules, grade_rows, activities_df) -> list[str]:
        obs = []
        if sub_modules:
            top = sub_modules.most_common(1)[0]
            obs.append(
                f"{top[0]} remains the dominant learning sub-module with {top[1]} conducted activities."
            )
        
        if grade_rows:
            activity_counts = [r["total"] for r in grade_rows]
            max_count = max(activity_counts)
            min_count = min(activity_counts)
            high_grades = [r["grade"] for r in grade_rows if r["total"] == max_count]
            low_grades = [r["grade"] for r in grade_rows if r["total"] == min_count]
            
            if len(high_grades) > 1:
                high_grade_str = "Grades " + ", ".join(high_grades[:-1]) + " and " + high_grades[-1]
            else:
                high_grade_str = f"Grade {high_grades[0]}"
                
            if len(low_grades) > 1:
                low_grade_str = "Grades " + ", ".join(low_grades[:-1]) + " and " + low_grades[-1]
            else:
                low_grade_str = f"Grade {low_grades[0]}"
                
            if set(high_grades) != set(low_grades):
                obs.append(
                    f"Activity distribution varies by grade: {high_grade_str} ({max_count}) vs {low_grade_str} ({min_count})."
                )
        
        date_from_str = None
        date_to_str = None
        if self.date_from:
            from_dt = parse_flexible_date(self.date_from)
            if pd.notna(from_dt):
                date_from_str = from_dt.strftime("%b %Y")
        if self.date_to:
            to_dt = parse_flexible_date(self.date_to)
            if pd.notna(to_dt):
                date_to_str = to_dt.strftime("%b %Y")
        
        months = activities_df["Date"].dropna()
        if not date_from_str and len(months) > 0:
            date_from_str = months.min().strftime("%b %Y")
        if not date_to_str and len(months) > 0:
            date_to_str = months.max().strftime("%b %Y")
            
        if date_from_str and date_to_str:
            obs.append(
                f"Implementation data spans {date_from_str} to {date_to_str} in the current academic cycle."
            )
        
        unique_sub_modules = len(sub_modules)
        obs.append(
            f"Students engaged across {unique_sub_modules} distinct STEAM sub-modules "
            f"including practical and conceptual modules."
        )
        
        while len(obs) < 4:
            obs.append("Continued tracking of section-wise delivery ensures transparent progress reporting.")
        return obs[:4]

    def _build_conclusion(
        self,
        activities: int,
        grades: int,
        completion: int,
        sub_modules: Counter[str],
        cumulative_activities: int,
        cumulative_sessions: int,
        cumulative_completion: int,
        cumulative_grades: int,
    ) -> str:
        report_month = self._report_end.strftime("%B") if self._report_end is not None else ""
        report_year = self._report_end.strftime("%Y") if self._report_end is not None else ""

        top_sub_modules = [name for name, _ in sub_modules.most_common(4) if name]
        sub_module_list = ", ".join(top_sub_modules) if top_sub_modules else "core STEAM modules"

        act_word = "activity" if activities == 1 else "activities"
        grd_word = "grade" if grades == 1 else "grades"
        cum_act_word = "activity" if cumulative_activities == 1 else "activities"
        cum_ses_word = "session" if cumulative_sessions == 1 else "sessions"
        cum_grd_word = "grade" if cumulative_grades == 1 else "grades"

        return (
            f"<strong>Monthly Summary:</strong> This month, the CognoSpace program delivered "
            f"{activities} hands-on {act_word} across {grades} {grd_word}, with learners engaging "
            f"through sub-modules including {sub_module_list}. Monthly completion rate for "
            f"{report_month} - {report_year} is {completion}%. "
            f"<strong>Year-to-Date Summary:</strong> Since the start of the academic year, the "
            f"program has delivered {cumulative_activities} {cum_act_word} across {cumulative_sessions} "
            f"{cum_ses_word} and {cumulative_grades} {cum_grd_word}, reflecting {cumulative_completion}% completion "
            f"against the full-year curriculum plan. "
            f"<strong>Together, we are building curious minds and innovative leaders of tomorrow.</strong>"
        )


def load_config(config_path: str | Path = "config.json") -> dict[str, Any]:
    path = Path(config_path)
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {}

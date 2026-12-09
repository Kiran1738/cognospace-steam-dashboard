"""
Google Sheets Master Database Sync & Cross-School Analytics Reader (gspread).
Handles idempotent upserts into `Sessions_Log` and `Curriculum_Plan`.
"""

from __future__ import annotations

import datetime
import hashlib
from typing import Any

import gspread
import pandas as pd
import streamlit as st

SESSIONS_TAB = "Sessions_Log"
CURRICULUM_TAB = "Curriculum_Plan"

SESSIONS_HEADERS = [
    "Record_ID",
    "School_Name",
    "School_Location",
    "Academic_Year",
    "Date",
    "Grade",
    "Section",
    "Time",
    "Status",
    "Reason_Category",
    "Students_Count",
    "Module",
    "Sub_Module",
    "Activity_Performed",
    "Positive_Feedback",
    "Negative_Feedback",
    "Comment_Intention",
    "Execution_Signal",
    "Last_Synced_UTC",
]

CURRICULUM_HEADERS = [
    "Curriculum_ID",
    "School_Name",
    "Academic_Year",
    "Grade",
    "Module",
    "Sub_Module",
    "Lesson_Plan",
    "Sections_Completed",
    "Total_Sections",
    "Is_Completed",
    "Last_Synced_UTC",
]


def is_sync_configured() -> bool:
    """Returns True when Streamlit secrets contain valid GCP and Sheet ID entries."""
    try:
        return (
            "gcp_service_account" in st.secrets
            and "google_sheets" in st.secrets
            and bool(st.secrets["google_sheets"].get("master_sheet_id", "").strip())
        )
    except Exception:
        return False


@st.cache_resource(ttl=1800)
def _get_spreadsheet() -> gspread.Spreadsheet:
    """Opens and caches the master Google Spreadsheet connection with a strict 15s timeout."""
    creds_dict = dict(st.secrets["gcp_service_account"])
    sheet_id = str(st.secrets["google_sheets"]["master_sheet_id"]).strip()
    client = gspread.service_account_from_dict(creds_dict)
    client.set_timeout(15)
    return client.open_by_key(sheet_id)


def _get_or_create_worksheet_with_rows(
    sh: gspread.Spreadsheet, title: str, headers: list[str]
) -> tuple[gspread.Worksheet, list[list[str]]]:
    """Fetches a worksheet and all its rows in a single API call, creating/initializing if needed."""
    try:
        ws = sh.worksheet(title)
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet(title=title, rows=2000, cols=len(headers))
        ws.append_row(headers, value_input_option="USER_ENTERED")
        return ws, [headers]

    all_rows = ws.get_all_values()
    if not all_rows:
        ws.append_row(headers, value_input_option="USER_ENTERED")
        return ws, [headers]
    if all_rows[0] != headers:
        ws.update(f"A1:{gspread.utils.rowcol_to_a1(1, len(headers))}", [headers])
        all_rows[0] = headers
    return ws, all_rows


def _make_id(*parts: Any) -> str:
    raw = "|".join(str(p or "").strip().lower() for p in parts)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def sync_school_workbook(
    school_name: str,
    school_location: str,
    academic_year: str,
    session_records: list[dict[str, Any]],
    curriculum_records: list[dict[str, Any]],
) -> tuple[bool, str]:
    """
    Upserts normalized session rows and curriculum lesson status into the master Google Sheet.
    Deduplicates via deterministic SHA-1 Record_ID / Curriculum_ID.
    """
    if not is_sync_configured():
        return False, "Google Sheets sync is not configured in secrets."

    try:
        sh = _get_spreadsheet()
        now_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

        # ── 1. Upsert Sessions_Log ──
        ws_sess, existing_sess_rows = _get_or_create_worksheet_with_rows(
            sh, SESSIONS_TAB, SESSIONS_HEADERS
        )
        id_to_row_num: dict[str, int] = {}
        for row_idx, r in enumerate(existing_sess_rows[1:], start=2):
            if r and r[0]:
                id_to_row_num[r[0]] = row_idx

        updates_batch: list[dict[str, Any]] = []
        new_rows: list[list[Any]] = []
        seen_ids: set[str] = set()

        for idx_item, rec in enumerate(session_records):
            rec_id = _make_id(
                school_name,
                academic_year,
                rec.get("Date", ""),
                rec.get("Grade", ""),
                rec.get("Section", ""),
                rec.get("Time", ""),
                rec.get("Activity_Performed", "") or f"row_{idx_item}",
            )
            if rec_id in seen_ids:
                rec_id = _make_id(rec_id, idx_item)
            seen_ids.add(rec_id)

            row_vals = [
                rec_id,
                school_name.strip(),
                school_location.strip(),
                academic_year.strip(),
                str(rec.get("Date", "")),
                str(rec.get("Grade", "")),
                str(rec.get("Section", "")),
                str(rec.get("Time", "")),
                str(rec.get("Status", "")),
                str(rec.get("Reason_Category", "")),
                str(rec.get("Students_Count", "")),
                str(rec.get("Module", "")),
                str(rec.get("Sub_Module", "")),
                str(rec.get("Activity_Performed", "")),
                str(rec.get("Positive_Feedback", "")),
                str(rec.get("Negative_Feedback", "")),
                str(rec.get("Comment_Intention", "")),
                str(rec.get("Execution_Signal", "")),
                now_utc,
            ]

            if rec_id in id_to_row_num:
                r_num = id_to_row_num[rec_id]
                end_col = gspread.utils.rowcol_to_a1(r_num, len(SESSIONS_HEADERS))
                updates_batch.append({"range": f"A{r_num}:{end_col}", "values": [row_vals]})
            else:
                new_rows.append(row_vals)

        if updates_batch:
            ws_sess.batch_update(updates_batch, value_input_option="USER_ENTERED")
        if new_rows:
            ws_sess.append_rows(new_rows, value_input_option="USER_ENTERED")

        # ── 2. Upsert Curriculum_Plan ──
        ws_curr, existing_curr_rows = _get_or_create_worksheet_with_rows(
            sh, CURRICULUM_TAB, CURRICULUM_HEADERS
        )
        curr_id_to_row: dict[str, int] = {}
        for row_idx, r in enumerate(existing_curr_rows[1:], start=2):
            if r and r[0]:
                curr_id_to_row[r[0]] = row_idx

        curr_updates: list[dict[str, Any]] = []
        curr_new: list[list[Any]] = []
        seen_curr_ids: set[str] = set()

        for idx_c, crec in enumerate(curriculum_records):
            c_id = _make_id(
                school_name,
                academic_year,
                crec.get("Grade", ""),
                crec.get("Sub_Module", ""),
                crec.get("Lesson_Plan", "") or f"lesson_{idx_c}",
            )
            if c_id in seen_curr_ids:
                c_id = _make_id(c_id, idx_c)
            seen_curr_ids.add(c_id)

            c_vals = [
                c_id,
                school_name.strip(),
                academic_year.strip(),
                str(crec.get("Grade", "")),
                str(crec.get("Module", "")),
                str(crec.get("Sub_Module", "")),
                str(crec.get("Lesson_Plan", "")),
                int(crec.get("Sections_Completed", 0)),
                int(crec.get("Total_Sections", 0)),
                "YES" if crec.get("Is_Completed") else "NO",
                now_utc,
            ]

            if c_id in curr_id_to_row:
                r_num = curr_id_to_row[c_id]
                end_col = gspread.utils.rowcol_to_a1(r_num, len(CURRICULUM_HEADERS))
                curr_updates.append({"range": f"A{r_num}:{end_col}", "values": [c_vals]})
            else:
                curr_new.append(c_vals)

        if curr_updates:
            ws_curr.batch_update(curr_updates, value_input_option="USER_ENTERED")
        if curr_new:
            ws_curr.append_rows(curr_new, value_input_option="USER_ENTERED")

        # Clear read cache so the Activity Execution Advisor sees fresh data immediately
        load_master_sessions.clear()
        load_master_curriculum.clear()

        total_synced = len(updates_batch) + len(new_rows)
        return True, (
            f"Synced {total_synced} session row(s) ({len(new_rows)} new, {len(updates_batch)} updated) "
            f"and {len(curriculum_records)} curriculum lesson(s) to Master Google Sheet."
        )
    except Exception as exc:
        return False, f"Google Sheets sync skipped ({exc})"


@st.cache_data(ttl=300, show_spinner=False)
def load_master_sessions() -> pd.DataFrame:
    """Reads all synced historical sessions across all schools for the Recommendation Engine."""
    if not is_sync_configured():
        return pd.DataFrame(columns=SESSIONS_HEADERS)
    try:
        sh = _get_spreadsheet()
        _, all_rows = _get_or_create_worksheet_with_rows(sh, SESSIONS_TAB, SESSIONS_HEADERS)
        if len(all_rows) <= 1:
            return pd.DataFrame(columns=SESSIONS_HEADERS)
        return pd.DataFrame(all_rows[1:], columns=all_rows[0])
    except Exception:
        return pd.DataFrame(columns=SESSIONS_HEADERS)


@st.cache_data(ttl=300, show_spinner=False)
def load_master_curriculum() -> pd.DataFrame:
    """Reads all synced curriculum completion rows across schools."""
    if not is_sync_configured():
        return pd.DataFrame(columns=CURRICULUM_HEADERS)
    try:
        sh = _get_spreadsheet()
        _, all_rows = _get_or_create_worksheet_with_rows(sh, CURRICULUM_TAB, CURRICULUM_HEADERS)
        if len(all_rows) <= 1:
            return pd.DataFrame(columns=CURRICULUM_HEADERS)
        return pd.DataFrame(all_rows[1:], columns=all_rows[0])
    except Exception:
        return pd.DataFrame(columns=CURRICULUM_HEADERS)

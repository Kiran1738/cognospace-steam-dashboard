"""
Generate CognoSpace Delivery Dashboard from Excel data.

Usage:
    python generate_report.py
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from chart_builder import build_all_charts, icon_camera_outline, icon_gallery_outline, icon_observation
from data_analyzer import SteamDataAnalyzer, load_config
from image_utils import build_activity_gallery, build_hex_photo_strip, path_to_data_uri

ROOT = Path(__file__).resolve().parent


def calculate_optimal_grid(n: int) -> tuple[int, int, list[int]]:
    """Calculate optimal (columns, rows, distribution) grid for n grade blocks.
    Returns (max_cols, num_rows, list of grades per row) for even distribution."""
    if n <= 0:
        return (0, 0, [])
    
    # Determine number of rows based on grade count
    if n <= 3:
        rows = 1
    elif n <= 6:
        rows = 2
    else:
        rows = 3
    
    # Specific distributions for common grade counts to match user requirements
    distributions = {
        1: [1],
        2: [2],
        3: [3],
        4: [2, 2],
        5: [3, 2],
        6: [3, 3],
        7: [3, 2, 2],
        8: [3, 3, 2],
        9: [3, 3, 3],
        10: [3, 3, 4],
    }
    
    if n in distributions:
        distribution = distributions[n]
    else:
        # Fallback: distribute evenly
        base = n // rows
        extra = n % rows
        distribution = []
        for i in range(rows):
            # First 'extra' rows get base + 1, rest get base
            count = base + (1 if i < extra else 0)
            distribution.append(count)
    
    # Max columns needed (for block sizing)
    max_cols = max(distribution) if distribution else 0
    
    return (max_cols, rows, distribution)


def main() -> int:
    os.chdir(ROOT)
    config = load_config(ROOT / "config.json")

    excel_path = ROOT / config.get("excel_file", "data/school_feedback.xlsx")
    if not excel_path.exists():
        print(f"ERROR: Excel file not found at {excel_path}")
        return 1

    print("Analysing Excel data...")
    analyzer = SteamDataAnalyzer(excel_path, config)
    analyzer.load()
    metrics = analyzer.compute_metrics()

    reporting = metrics.get("reporting", {})
    print(
        f"Reporting period: {reporting.get('report_start')} → {reporting.get('report_end')} | "
        f"Academic year start: {reporting.get('academic_year_start')}"
    )
    if reporting.get("invalid_date_count", 0):
        print(
            f"WARNING: {reporting['invalid_date_count']} source date value(s) could not be parsed. "
            "They are excluded from date-based monthly/YTD calculations until corrected in the workbook."
        )

    # Determine month name from data (calculate first for chart titles)
    date_from_str = config.get("date_from", "")
    date_to_str = config.get("date_to", "")
    report_month = ""
    if date_to_str:
        try:
            import datetime
            # Parse date in DD/MM/YYYY
            day, month, year = map(int, date_to_str.split("/"))
            dt = datetime.date(year, month, day)
            report_month = dt.strftime("%B") # full month name
        except:
            pass
    if not report_month:
        try:
            # Use metrics to get activities data
            activities_df = analyzer._activities
            if activities_df is not None and "Date" in activities_df.columns:
                dates = activities_df["Date"].dropna()
                if len(dates) > 0:
                    last_date = dates.max()
                    report_month = last_date.strftime("%B")
        except:
            pass
    if not report_month:
        # Fallback: current month
        import datetime
        report_month = datetime.date.today().strftime("%B")

    charts = build_all_charts(metrics, report_month)

    images_dir = ROOT / "images"
    hex_strip = build_hex_photo_strip([
        images_dir / "student1.jpg",
        images_dir / "student2.jpg",
        images_dir / "student3.jpg",
        images_dir / "hyderabad-ri8e6ugsby.jpg",
    ])

    activity_dir = ROOT / "activity images"

    # First get grades to know how many we have
    temp_gallery = build_activity_gallery(activity_dir, max_images=6)
    grade_count = len(temp_gallery)
    max_cols, rows, distribution = calculate_optimal_grid(grade_count)

    # Now calculate block dimensions based on max_cols, rows
    # Page content height (from gallery canvas td) is 1088px
    content_height = 1088
    banner_padding_top = 7
    banner_padding_bottom = 5
    banner_height = 38
    available_height = content_height - (banner_padding_top + banner_height + banner_padding_bottom)
    available_width = 1587 - 36
    # Subtract row gaps (between gallery rows)
    row_gap = 1
    total_row_gaps = row_gap * (rows - 1) if rows > 1 else 0
    block_h = int((available_height - total_row_gaps) / rows) - 8  # Reduced padding for larger blocks
    block_w = int(available_width / max_cols) - 6  # Reduced padding for larger blocks

    # Create gallery rows based on distribution (varying columns per row)
    # Rebuild gallery for each row with specific block width to fill page width
    gallery_rows = []
    cursor = 0
    for row_count in distribution:
        # Calculate block width for this row to fill page width
        row_block_w = int((available_width - 12) / row_count) - 8  # 12 for page padding, 8 for gaps
        
        # Build gallery for this row with its specific block width
        row_gallery = build_activity_gallery(
            activity_dir,
            block_w=row_block_w,
            block_h=block_h,
            title_h=18,
            pad=8,
            gap=4,
            max_images=6,
            jpeg_quality=92,
        )
        
        # Extract only the items for this row
        row_items = row_gallery[cursor:cursor + row_count]
        cursor += row_count
        gallery_rows.append(row_items)

    total_grades = sum(distribution)
    if gallery_rows:
        print(f"Activity Showcase: {total_grades} grade album(s) in {rows} rows with distribution {distribution} from {activity_dir}")
    else:
        print(f"Activity Showcase: no grade folders found in {activity_dir} (page skipped)")

    context = {
        "school_name": config.get("school_name", "School Name"),
        "school_location": config.get("school_location", ""),
        "academic_year": config.get("academic_year", "2026-27"),
        "company_name": config.get("company_name", "CognoSpace Experiential Learning"),
        "report_subtitle": config.get(
            "report_subtitle",
            "Experiential Learning Progress Across All Grades",
        ),
        "school_logo": path_to_data_uri(ROOT / "logos" / "school_logo.png"),
        "company_logo": path_to_data_uri(ROOT / "logos" / "company_logo.png"),
        "report_month": report_month,
        "hex_photo_strip": hex_strip,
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

    output_dir = ROOT / "output"
    output_dir.mkdir(exist_ok=True)

    # ── Page 1 : Delivery Dashboard ──────────────────────────────
    page1_html = env.get_template("steam_report.html").render(**context)
    page1_html_path = output_dir / "CognoSpace_Delivery_Dashboard.html"
    page1_html_path.write_text(page1_html, encoding="utf-8")

    print("\n" + "=" * 50)
    print(" COGNOSPACE DELIVERY DASHBOARD GENERATED")
    print("=" * 50)
    print(f"\nHTML Report : {page1_html_path}")
    kpis = metrics["kpis"]
    print(f"  Grades     : {kpis['grades_covered']} ({kpis['grades_range']})")
    print(f"  Activities : {kpis['total_activities']}")
    print(f"  Sessions   : {kpis['total_sessions']}")
    print(f"  Completion : {kpis['completion_rate']}%")

    # Each page is rendered from its own self-contained single-page template
    # and converted to its own single-page PDF (the same proven-reliable path
    # the original single-page report always used). This sidesteps wkhtmltopdf's
    # unreliable in-document page-break handling entirely -- the two PDFs are
    # then stitched together, guaranteeing exactly N pages, no split footers,
    # no stray blank/extra pages.
    pdf_parts: list[Path] = []
    page1_pdf = _generate_pdf(page1_html_path, output_dir / "_page1_dashboard.pdf", label="Page 1 (Dashboard)")
    if page1_pdf:
        pdf_parts.append(page1_pdf)

    # ── Page 2 : Activity Showcase (only if grade albums exist) ──
    if gallery_rows:
        page2_html = env.get_template("steam_report_gallery.html").render(**context)
        page2_html_path = output_dir / "CognoSpace_Delivery_Dashboard_activity_showcase.html"
        page2_html_path.write_text(page2_html, encoding="utf-8")
        print(f"HTML Report : {page2_html_path}")

        page2_pdf = _generate_pdf(page2_html_path, output_dir / "_page2_gallery.pdf", label="Page 2 (Activity Showcase)")
        if page2_pdf:
            pdf_parts.append(page2_pdf)

    final_pdf_path = output_dir / "CognoSpace_Delivery_Dashboard.pdf"
    if len(pdf_parts) >= 2:
        merged = _merge_pdfs(pdf_parts, final_pdf_path)
        if merged:
            print(f"\nPDF Report  : {merged}  ({len(pdf_parts)} pages, A3 landscape)")
        else:
            print("\nPDF: Could not merge pages (install pypdf: pip install pypdf). "
                  f"Individual page PDFs are available in {output_dir}")
    elif len(pdf_parts) == 1:
        # Only one renderable page (e.g. no activity images yet) -- use it directly.
        target = _writable_target(final_pdf_path)
        pdf_parts[0].replace(target)
        print(f"\nPDF Report  : {target}  (A3 landscape, full page)")
    else:
        print("\nPDF: Install wkhtmltopdf or Google Chrome to generate PDF.")

    for tmp in (output_dir / "_page1_dashboard.pdf", output_dir / "_page2_gallery.pdf"):
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass

    return 0


def _chrome_pdf_paths() -> list[Path]:
    return [
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    ]


def _writable_target(pdf_path: Path) -> Path:
    """
    Return a path we can actually write to. If pdf_path exists and is locked
    (open in a viewer, mid-sync in OneDrive, etc.), fall back to a sibling
    filename instead of crashing the whole report generation run.
    """
    if not pdf_path.exists():
        return pdf_path
    try:
        pdf_path.unlink()
        return pdf_path
    except OSError:
        fallback = pdf_path.with_stem(pdf_path.stem + "_new")
        try:
            if fallback.exists():
                fallback.unlink()
        except OSError:
            pass
        return fallback


def _generate_pdf_chrome(html_path: Path, pdf_path: Path) -> Path | None:
    browser = next((p for p in _chrome_pdf_paths() if p.exists()), None)
    if not browser:
        return None

    html_uri = html_path.resolve().as_uri()
    target = _writable_target(pdf_path)

    for headless in ("--headless=new", "--headless"):
        try:
            subprocess.run(
                [
                    str(browser),
                    headless,
                    "--disable-gpu",
                    "--no-sandbox",
                    "--window-size=1587,1122",
                    "--force-device-scale-factor=1",
                    f"--print-to-pdf={target.resolve()}",
                    "--no-pdf-header-footer",
                    html_uri,
                ],
                check=True,
                timeout=120,
                stderr=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
            )
            if target.exists() and target.stat().st_size > 5000:
                return target
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError):
            continue
    return None


def _generate_pdf_wkhtml(html_path: Path, pdf_path: Path) -> Path | None:
    wkhtml_paths = [
        Path(r"C:\Program Files\wkhtmltopdf\bin\wkhtmltopdf.exe"),
        Path(r"C:\Program Files (x86)\wkhtmltopdf\bin\wkhtmltopdf.exe"),
    ]
    wkhtml = next((p for p in wkhtml_paths if p.exists()), None)
    if not wkhtml:
        return None

    target = _writable_target(pdf_path)

    try:
        import pdfkit

        options = {
            "enable-local-file-access": None,
            "page-size": "A3",
            "orientation": "Landscape",
            "margin-top": "0",
            "margin-right": "0",
            "margin-bottom": "0",
            "margin-left": "0",
            "encoding": "UTF-8",
            "dpi": 96,
            "image-dpi": 150,
            "zoom": 1.0,
            "viewport-size": "1587x1122",
            "javascript-delay": 1000,
            "no-stop-slow-scripts": None,
            "disable-smart-shrinking": None,
            "quiet": None,
        }
        pdfkit.from_file(
            str(html_path.resolve()),
            str(target.resolve()),
            configuration=pdfkit.configuration(wkhtmltopdf=str(wkhtml)),
            options=options,
        )
        if target.exists() and target.stat().st_size > 5000:
            return target
        return None
    except Exception:
        return None


def _generate_pdf(html_path: Path, pdf_path: Path, label: str = "") -> Path | None:
    tag = f" ({label})" if label else ""
    result = _generate_pdf_wkhtml(html_path, pdf_path)
    if result:
        print(f"  Rendered{tag}: {result.name}  [wkhtmltopdf]")
        return result

    result = _generate_pdf_chrome(html_path, pdf_path)
    if result:
        print(f"  Rendered{tag}: {result.name}  [Chrome/Edge]")
        return result

    return None


def _merge_pdfs(pdf_paths: list[Path], out_path: Path) -> Path | None:
    """Stitch single-page PDFs into one multi-page PDF, in order."""
    try:
        from pypdf import PdfWriter
    except ImportError:
        return None

    target = _writable_target(out_path)
    try:
        writer = PdfWriter()
        for p in pdf_paths:
            writer.append(str(p))
        with open(target, "wb") as f:
            writer.write(f)
        return target if target.exists() and target.stat().st_size > 5000 else None
    except Exception:
        return None


if __name__ == "__main__":
    sys.exit(main())

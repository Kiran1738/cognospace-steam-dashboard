"""Create hexagonal student images as PNG for reliable PDF rendering."""

from __future__ import annotations

import base64
import io
import math
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps


def _hexagon_points(w: int, h: int) -> list[tuple[int, int]]:
    return [
        (w // 2, 2),
        (w - 2, int(h * 0.25)),
        (w - 2, int(h * 0.75)),
        (w // 2, h - 2),
        (2, int(h * 0.75)),
        (2, int(h * 0.25)),
    ]


GOLD_BORDER = (255, 223, 64, 255)       # #FFDF40 bright golden yellow
GOLD_BORDER_MID = (255, 200, 40, 255)   # #FFC828 warm gold
GOLD_BORDER_DARK = (184, 134, 11, 255)    # #B8860B dark goldenrod


def image_to_hex_png(path: Path, size: tuple[int, int] = (88, 96)) -> Image.Image:
    """Load image, crop to cover, clip to hexagon with soft glowing golden border."""
    w, h = size
    base = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    if not path.exists():
        src = Image.new("RGBA", (w, h), (200, 210, 220, 255))
    else:
        src = Image.open(path).convert("RGBA")
        src = ImageOps.fit(src, (w, h), method=Image.Resampling.LANCZOS)

    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).polygon(_hexagon_points(w, h), fill=255)
    base.paste(src, (0, 0), mask)

    # Create soft glowing golden border
    draw = ImageDraw.Draw(base)
    pts = _hexagon_points(w, h)
    # Outer soft glow
    draw.polygon(pts, outline=(255, 223, 64, 100), width=4)
    # Inner bright border
    draw.polygon(pts, outline=(255, 240, 150, 255), width=2)
    return base


def build_hex_photo_strip(
    paths: list[Path],
    hex_size: tuple[int, int] = (98, 106),
) -> str:
    """
    Honeycomb cluster of four student photos for the header (reference layout).
    """
    if len(paths) < 4:
        paths = list(paths) + [paths[-1]] * (4 - len(paths))

    hexes = [image_to_hex_png(p, hex_size) for p in paths[:4]]
    w, h = hex_size

    # Top center, middle-left, middle-right, bottom center
    positions = [
        (w // 2 + 6, 0),
        (0, int(h * 0.72)),
        (w + 10, int(h * 0.72)),
        (w // 2 + 6, int(h * 1.42)),
    ]
    canvas = Image.new("RGBA", (w * 2 + 14, int(h * 2.38)), (0, 0, 0, 0))
    for img, (ox, oy) in zip(hexes, positions):
        canvas.paste(img, (ox, oy), img)

    buf = io.BytesIO()
    canvas.save(buf, format="PNG", optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def path_to_data_uri(path: Path) -> str:
    if not path.exists():
        return ""
    suffix = path.suffix.lower().lstrip(".")
    mime = "image/jpeg" if suffix in ("jpg", "jpeg") else f"image/{suffix}"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


# ══════════════════════════════════════════════════════════════════
#  Activity Showcase gallery (grade-wise multi image albums, page 2)
# ══════════════════════════════════════════════════════════════════

IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp")

# Distinct header colors cycling per grade block (matches reference showcase).
GRADE_PALETTE = [
    "#2f9e44",  # I    - green
    "#f2790f",  # II   - orange
    "#1565c0",  # III  - blue
    "#6a3fb5",  # IV   - purple
    "#d6295e",  # V    - pink / crimson
    "#0f9b8e",  # VI   - teal
    "#0b2d52",  # VII  - navy
    "#e8590c",  # VIII - orange-red
    "#5f3dc4",  # IX   - indigo
    "#be4bdb",  # X    - magenta
]


def _int_to_roman(num: int) -> str:
    if num == 0:
        return "PRE-K"
    vals = [
        (1000, "M"), (900, "CM"), (500, "D"), (400, "CD"),
        (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
        (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"),
    ]
    out = []
    for v, sym in vals:
        while num >= v:
            out.append(sym)
            num -= v
    return "".join(out)


def _balanced_row_sizes(n: int) -> list[int]:
    """Split n images into visually balanced rows as per user request:
    2 → 2 rows of 1,
    3 → 2 rows (2,1),
    4 → 2 rows (2,2),
    5 → 2 rows (3,2),
    6 → 3 rows (2,2,2) to maintain image size."""
    if n <=0:
        return []
    if n == 2:
        return [1,1]
    if n ==3:
        return [2,1]
    if n ==4:
        return [2,2]
    if n ==5:
        return [3,2]
    if n ==6:
        return [2,2,2]  # 3 rows of 2 to maintain image size
    # fallback for other counts
    if n <= 3:
        return [n]
    elif n ==4:
        return [2,2]
    else:
        rows = math.ceil(n / 3)
        base, extra = divmod(n, rows)
        return [base + (1 if i < extra else 0) for i in range(rows)]


def image_to_data_uri_sized(path: Path, size: tuple[int, int], quality: int = 92) -> str:
    """Resize an image to fit within an exact pixel size (contain, not cover) without cropping, add white background, and return a JPEG data URI."""
    target_w, target_h = max(1, size[0]), max(1, size[1])
    if not path.exists():
        src = Image.new("RGB", (target_w, target_h), (214, 221, 230))
    else:
        src = Image.open(path).convert("RGB")
        # Resize without losing aspect ratio, use LANCZOS for high quality
        src.thumbnail((target_w, target_h), Image.Resampling.LANCZOS)
        # Create a white background canvas
        canvas = Image.new("RGB", (target_w, target_h), (255, 255, 255))
        # Calculate position to paste the resized image (centered)
        paste_x = (target_w - src.width) // 2
        paste_y = (target_h - src.height) // 2
        canvas.paste(src, (paste_x, paste_y))
        src = canvas
    buf = io.BytesIO()
    src.save(buf, format="JPEG", quality=quality, optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def build_activity_gallery(
    activity_dir: Path,
    block_w: int = 506,
    block_h: int = 296,
    title_h: int = 30,
    pad: int = 9,
    gap: int = 6,
    max_images: int = 6,
    jpeg_quality: int = 78,
) -> list[dict]:
    """
    Scan `activity_dir` for grade-wise sub-folders (e.g. grade1, grade2, ...)
    and build a render-ready gallery: one block per grade, images arranged
    into balanced rows (2, 3, 4, 5... images) sized to exactly fill the block.
    """
    if not activity_dir.exists():
        return []

    grade_folders: list[tuple[int, Path]] = []
    for p in sorted(activity_dir.iterdir()):
        if not p.is_dir():
            continue
        m = re.search(r"(\d+)", p.name)
        if not m:
            continue
        grade_folders.append((int(m.group(1)), p))
    grade_folders.sort(key=lambda x: x[0])

    area_w = block_w - 2 * pad
    area_h = block_h - title_h - 2 * pad

    gallery: list[dict] = []
    for idx, (num, folder) in enumerate(grade_folders):
        img_paths = sorted(
            f for f in folder.iterdir()
            if f.is_file() and f.suffix.lower() in IMAGE_EXTS
        )[:max_images]
        if not img_paths:
            continue

        row_sizes = _balanced_row_sizes(len(img_paths))
        n_rows = len(row_sizes)
        rows: list[list[dict]] = []
        cursor = 0
        for cols in row_sizes:
            row_h = max(1, round((area_h - gap * (n_rows - 1)) / n_rows))
            col_w = max(1, round((area_w - gap * (cols - 1)) / cols))
            row_imgs = []
            for _ in range(cols):
                img_path = img_paths[cursor]
                cursor += 1
                uri = image_to_data_uri_sized(img_path, (col_w, row_h), jpeg_quality)
                row_imgs.append({"uri": uri, "w": col_w, "h": row_h})
            rows.append(row_imgs)

        gallery.append({
            "label": f"GRADE {_int_to_roman(num)}",
            "color": GRADE_PALETTE[idx % len(GRADE_PALETTE)],
            "count": len(img_paths),
            "rows": rows,
        })

    return gallery

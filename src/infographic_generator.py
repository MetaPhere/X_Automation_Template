"""
infographic_generator.py - World-class infographic renderer for viral Twitter content.

Pure Pillow.  Pixel-exact.  Every element measured before drawing.
Designed for maximum visual impact and virality on Twitter/X.

Supported types:
  bar_chart         Horizontal comparison bars (2-5 items)
  comparison_table  Feature comparison grid (2-4 columns, 2-6 rows)
  step_diagram      Sequential numbered steps (3-6)
  stat_callout      Single bold statistic with context

Canvas: 1200 x 675 px  (Twitter optimal 16:9)
"""

import logging
from pathlib import Path
from typing import List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

logger = logging.getLogger(__name__)

# ─── Canvas ──────────────────────────────────────────────────────────────────
OUTPUT_PATH = "/tmp/bot_infographic.png"
IMG_W = 1200
IMG_H = 675

# ─── Zone heights ────────────────────────────────────────────────────────────
TOP_ACCENT = 5        # thin accent bar at very top
HEADER_H = 100        # title block
FOOTER_H = 52         # branding bar
SIDE_PAD = 55         # left/right content padding

CONTENT_TOP = HEADER_H
CONTENT_BOT = IMG_H - FOOTER_H
CONTENT_H = CONTENT_BOT - CONTENT_TOP          # 523 px
CONTENT_W = IMG_W - 2 * SIDE_PAD               # 1090 px

# ─── Font paths (Ubuntu + macOS fallbacks) ───────────────────────────────────
FONT_BOLD = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
]
FONT_REG = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
]

# ─── Color schemes ───────────────────────────────────────────────────────────
SCHEMES = {
    "gold_dark": {
        "bg":         "#0D1B2A",
        "header_bg":  "#081420",
        "primary":    "#D4A843",
        "primary_lt": "#E8C872",
        "secondary":  "#F0DBA0",
        "text":       "#F5F5F5",
        "subtext":    "#8AAABE",
        "muted":      "#2A4058",
        "row_even":   "#111F30",
        "row_odd":    "#0D1B2A",
        "bar_colors": ["#D4A843", "#5BA3D9", "#3DCC7A", "#E8655A", "#B07CD8"],
    },
    "blue_professional": {
        "bg":         "#0A1628",
        "header_bg":  "#061020",
        "primary":    "#3B82F6",
        "primary_lt": "#60A5FA",
        "secondary":  "#93C5FD",
        "text":       "#F5F5F5",
        "subtext":    "#7FAABB",
        "muted":      "#1A3352",
        "row_even":   "#0E1C34",
        "row_odd":    "#0A1628",
        "bar_colors": ["#3B82F6", "#10B981", "#F59E0B", "#EF4444", "#A78BFA"],
    },
    "green_wealth": {
        "bg":         "#0B1F14",
        "header_bg":  "#061510",
        "primary":    "#10B981",
        "primary_lt": "#34D399",
        "secondary":  "#A7F3D0",
        "text":       "#F5F5F5",
        "subtext":    "#6EAA88",
        "muted":      "#163D28",
        "row_even":   "#0E2A1C",
        "row_odd":    "#0B1F14",
        "bar_colors": ["#10B981", "#D4A843", "#3B82F6", "#EF4444", "#A78BFA"],
    },
}
DEFAULT_SCHEME = "gold_dark"


def _font(paths: list, size: int) -> ImageFont.FreeTypeFont:
    for p in paths:
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            pass
    return ImageFont.load_default()


def _tw(text: str, font) -> int:
    bb = font.getbbox(text)
    return bb[2] - bb[0]


def _th(text: str, font) -> int:
    bb = font.getbbox(text)
    return bb[3] - bb[1]


def _fit_font(paths: list, text: str, max_w: int, max_h: int,
              start: int = 48, minimum: int = 10) -> ImageFont.FreeTypeFont:
    for size in range(start, minimum - 1, -1):
        f = _font(paths, size)
        if _tw(text, f) <= max_w and _th(text, f) <= max_h:
            return f
    return _font(paths, minimum)


def _wrap_px(text: str, font, max_px: int) -> List[str]:
    words = str(text).split()
    lines: List[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if _tw(cand, font) <= max_px:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines or [str(text)]


def _hex(h: str) -> Tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _get_scheme(name: str) -> dict:
    return SCHEMES.get(name, SCHEMES[DEFAULT_SCHEME])


def _new_canvas(scheme: dict) -> Tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", (IMG_W, IMG_H), scheme["bg"])
    draw = ImageDraw.Draw(img)
    return img, draw


def _draw_header(draw: ImageDraw.ImageDraw, title: str, subtitle: str,
                 scheme: dict) -> None:
    draw.rectangle([0, 0, IMG_W, HEADER_H], fill=scheme["header_bg"])
    draw.rectangle([0, 0, IMG_W, TOP_ACCENT], fill=scheme["primary"])

    max_title_w = 900
    f_title = _fit_font(FONT_BOLD, title, max_title_w, 38, start=32, minimum=16)
    tw = _tw(title, f_title)
    th = _th(title, f_title)
    title_y = TOP_ACCENT + 14
    draw.text((IMG_W // 2, title_y), title,
              fill=scheme["primary"], font=f_title, anchor="mt")
    title_bot = title_y + th

    ul_w = min(tw + 80, max_title_w)
    ul_x0 = (IMG_W - ul_w) // 2
    ul_y = title_bot + 6
    draw.rectangle([ul_x0, ul_y, ul_x0 + ul_w, ul_y + 3], fill=scheme["primary"])

    if subtitle:
        f_sub = _fit_font(FONT_REG, subtitle, max_title_w, 20, start=16, minimum=11)
        sub_y = ul_y + 10
        draw.text((IMG_W // 2, sub_y), subtitle,
                  fill=scheme["subtext"], font=f_sub, anchor="mt")


def _add_branding(img: Image.Image, scheme: dict,
                  handle: str = "@Bot") -> Image.Image:
    img = img.convert("RGBA")
    draw = ImageDraw.Draw(img)
    w, h = img.size

    f_footer = _font(FONT_BOLD, 16)
    f_wm = _font(FONT_BOLD, 15)

    fy = h - FOOTER_H
    draw.rectangle([0, fy, w, h], fill=scheme["primary"])
    draw.text((SIDE_PAD, fy + FOOTER_H // 2), handle,
              fill=scheme["bg"], font=f_footer, anchor="lm")
    draw.text((w - SIDE_PAD, fy + FOOTER_H // 2),
              "Follow for more",
              fill=scheme["bg"], font=f_footer, anchor="rm")
    draw.ellipse([w // 2 - 4, fy + FOOTER_H // 2 - 4,
                  w // 2 + 4, fy + FOOTER_H // 2 + 4], fill=scheme["bg"])

    badge = f" {handle} "
    bb = f_wm.getbbox(badge)
    btw = bb[2] - bb[0]
    bth = bb[3] - bb[1]
    px, py = 14, 7
    bw, bh = btw + px * 2, bth + py * 2
    bx = w - bw - 16
    by = HEADER_H + 10
    rad = bh // 2

    pri = _hex(scheme["primary"])
    bg_c = _hex(scheme["bg"])
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.rounded_rectangle([bx - 2, by - 2, bx + bw + 2, by + bh + 2],
                         radius=rad + 2, fill=(*pri, 200))
    od.rounded_rectangle([bx, by, bx + bw, by + bh],
                         radius=rad, fill=(*bg_c, 220))
    img = Image.alpha_composite(img, overlay)
    draw = ImageDraw.Draw(img)
    draw.text((bx + bw // 2, by + bh // 2), badge,
              fill=scheme["primary"], font=f_wm, anchor="mm")

    draw.rectangle([0, 0, w - 1, h - 1], outline=scheme["primary"], width=3)

    return img.convert("RGB")


# ── BAR CHART ────────────────────────────────────────────────────────────────

def _render_bar_chart(spec: dict, scheme: dict, handle: str) -> Image.Image:
    data = spec.get("data", {})
    labels = [str(l) for l in data.get("labels", [])]
    values_raw = data.get("values", [])
    unit = str(data.get("unit", ""))
    title = spec.get("title", "Comparison")
    sub = spec.get("subtitle") or ""

    if not labels or not values_raw:
        labels = ["Data unavailable"]
        values_raw = [0]

    values = [float(v) for v in values_raw]
    n = len(labels)
    max_v = max(values) if values else 1
    if max_v == 0:
        max_v = 1

    img, draw = _new_canvas(scheme)
    _draw_header(draw, title, sub, scheme)

    pad_top = 22
    pad_bot = 10
    avail_h = CONTENT_H - pad_top - pad_bot
    row_h = avail_h / n
    bar_h = int(min(row_h * 0.55, 56))
    bar_h = max(bar_h, 24)

    max_label_w = int(CONTENT_W * 0.32)
    label_sz = min(int(bar_h * 0.7), 22)
    while label_sz > 10:
        fl = _font(FONT_BOLD, label_sz)
        if max((_tw(l, fl) for l in labels), default=0) <= max_label_w:
            break
        label_sz -= 1
    f_label = _font(FONT_BOLD, label_sz)

    val_sz = min(int(bar_h * 0.7), 22)
    f_val = _font(FONT_BOLD, val_sz)
    val_strs = [f"{v:g}{unit}" for v in values]
    max_val_w = max((_tw(v, f_val) for v in val_strs), default=50) + 8

    label_w = max((_tw(l, f_label) for l in labels), default=80) + 20
    gap = 14
    bar_x0 = SIDE_PAD + label_w + gap
    bar_x1 = IMG_W - SIDE_PAD - max_val_w - gap
    bar_zone_w = max(bar_x1 - bar_x0, 100)

    colors = scheme["bar_colors"]

    for i, (label, value, val_str) in enumerate(zip(labels, values, val_strs)):
        cy = CONTENT_TOP + pad_top + int((i + 0.5) * row_h)
        by0 = cy - bar_h // 2
        by1 = cy + bar_h // 2

        ry0 = CONTENT_TOP + pad_top + int(i * row_h)
        ry1 = ry0 + int(row_h)
        row_bg = scheme["row_even"] if i % 2 == 0 else scheme["row_odd"]
        draw.rectangle([SIDE_PAD - 8, ry0, IMG_W - SIDE_PAD + 8, ry1], fill=row_bg)

        draw.line([bar_x0, cy, bar_x1, cy], fill=scheme["muted"], width=1)

        bar_px = int((value / max_v) * bar_zone_w)
        bar_px = max(bar_px, 6)
        color = colors[i % len(colors)]

        try:
            draw.rounded_rectangle([bar_x0, by0, bar_x0 + bar_px, by1],
                                   radius=bar_h // 4, fill=color)
        except Exception:
            draw.rectangle([bar_x0, by0, bar_x0 + bar_px, by1], fill=color)

        cap = min(5, bar_px)
        hl_color = scheme["primary_lt"]
        draw.rectangle([bar_x0 + bar_px - cap, by0 + 2,
                        bar_x0 + bar_px, by1 - 2], fill=hl_color)

        draw.text((bar_x0 - gap, cy), label,
                  fill=scheme["text"], font=f_label, anchor="rm")

        draw.text((bar_x0 + bar_px + 10, cy), val_str,
                  fill=color, font=f_val, anchor="lm")

    return _add_branding(img, scheme, handle)


# ── COMPARISON TABLE ─────────────────────────────────────────────────────────

def _render_comparison_table(spec: dict, scheme: dict, handle: str) -> Image.Image:
    data = spec.get("data", {})
    headers = [str(h) for h in data.get("headers", ["Feature", "Option A", "Option B"])]
    rows = [[str(c) for c in r] for r in data.get("rows", [])]
    title = spec.get("title", "Comparison")
    sub = spec.get("subtitle") or ""

    if not rows:
        rows = [["No data"] + ["—"] * (len(headers) - 1)]

    n_cols = len(headers)
    n_rows = len(rows)
    total_rows = n_rows + 1

    img, draw = _new_canvas(scheme)
    _draw_header(draw, title, sub, scheme)

    pad_top = 16
    pad_bot = 8
    avail_h = CONTENT_H - pad_top - pad_bot
    row_h = int(min(avail_h / total_rows, 72))
    row_h = max(row_h, 30)

    first_w = int(CONTENT_W * 0.32)
    other_w = (CONTENT_W - first_w) // max(n_cols - 1, 1)
    col_ws = [first_w] + [other_w] * (n_cols - 1)
    col_xs = [SIDE_PAD + sum(col_ws[:i]) for i in range(n_cols)]

    cell_pad = 16
    fsz = 17
    while fsz > 9:
        f = _font(FONT_BOLD, fsz)
        ok = all(
            _tw(str(cell), f) <= col_ws[min(ci, n_cols - 1)] - cell_pad
            for row in [headers] + rows
            for ci, cell in enumerate(row[:n_cols])
        )
        if ok:
            break
        fsz -= 1
    f_hdr = _font(FONT_BOLD, fsz)
    f_cell = _font(FONT_REG, max(fsz - 1, 9))
    f_feat = _font(FONT_BOLD, max(fsz - 1, 9))

    table_y = CONTENT_TOP + pad_top

    draw.rectangle([SIDE_PAD, table_y, SIDE_PAD + CONTENT_W, table_y + row_h],
                   fill=scheme["primary"])
    for ci, hdr in enumerate(headers):
        cx = col_xs[ci] + col_ws[ci] // 2
        cy = table_y + row_h // 2
        draw.text((cx, cy), hdr, fill=scheme["header_bg"], font=f_hdr, anchor="mm")

    for ri, row in enumerate(rows):
        ry = table_y + row_h * (ri + 1)
        bg = scheme["row_even"] if ri % 2 == 0 else scheme["row_odd"]
        draw.rectangle([SIDE_PAD, ry, SIDE_PAD + CONTENT_W, ry + row_h], fill=bg)

        for ci, cell in enumerate(row[:n_cols]):
            cx = col_xs[ci] + col_ws[ci] // 2
            cy = ry + row_h // 2
            fnt = f_feat if ci == 0 else f_cell
            txt = str(cell)
            max_cell_w = col_ws[ci] - cell_pad
            while _tw(txt, fnt) > max_cell_w and len(txt) > 4:
                txt = txt[:-4] + "..."
            clr = scheme["text"] if ci == 0 else scheme["secondary"]
            draw.text((cx, cy), txt, fill=clr, font=fnt, anchor="mm")

        bot_y = ry + row_h
        draw.line([SIDE_PAD, bot_y, SIDE_PAD + CONTENT_W, bot_y],
                  fill=scheme["muted"], width=1)

    for ci in range(1, n_cols):
        x = col_xs[ci]
        draw.line([x, table_y, x, table_y + row_h * total_rows],
                  fill=scheme["muted"], width=1)

    table_bot = table_y + row_h * total_rows
    draw.rectangle([SIDE_PAD, table_y, SIDE_PAD + CONTENT_W, table_bot],
                   outline=scheme["primary"], width=2)

    return _add_branding(img, scheme, handle)


# ── STEP DIAGRAM ─────────────────────────────────────────────────────────────

def _render_step_diagram(spec: dict, scheme: dict, handle: str) -> Image.Image:
    data = spec.get("data", {})
    steps = [str(s) for s in data.get("steps", ["No steps provided"])]
    title = spec.get("title", "How To")
    sub = spec.get("subtitle") or ""

    n = len(steps)

    img, draw = _new_canvas(scheme)
    _draw_header(draw, title, sub, scheme)

    pad_top = 18
    pad_bot = 8
    avail_h = CONTENT_H - pad_top - pad_bot
    step_h = int(avail_h / n)
    step_h = max(min(step_h, 100), 40)

    cr = min(step_h // 2 - 6, 24)
    cr = max(cr, 14)
    circle_cx = SIDE_PAD + cr + 16
    text_x = circle_cx + cr + 22
    text_max_w = IMG_W - SIDE_PAD - text_x - 16

    fsz = 20
    while fsz > 10:
        f = _font(FONT_REG, fsz)
        line_h = _th("Ag", f) + 4
        fits = all(
            len(_wrap_px(s, f, text_max_w)) * line_h <= step_h - 14
            for s in steps
        )
        if fits:
            break
        fsz -= 1
    f_step = _font(FONT_REG, fsz)
    f_num = _font(FONT_BOLD, min(cr + 4, 22))
    line_h = _th("Ag", f_step) + 5

    for i, step in enumerate(steps):
        sy = CONTENT_TOP + pad_top + i * step_h

        row_bg = scheme["row_even"] if i % 2 == 0 else scheme["row_odd"]
        draw.rectangle([SIDE_PAD, sy + 3, IMG_W - SIDE_PAD, sy + step_h - 3],
                       fill=row_bg)

        cy = sy + step_h // 2
        draw.ellipse([circle_cx - cr - 3, cy - cr - 3,
                      circle_cx + cr + 3, cy + cr + 3],
                     fill=scheme["muted"])
        draw.ellipse([circle_cx - cr, cy - cr,
                      circle_cx + cr, cy + cr],
                     fill=scheme["primary"])
        draw.text((circle_cx, cy), str(i + 1),
                  fill=scheme["header_bg"], font=f_num, anchor="mm")

        if i < n - 1:
            line_top = cy + cr + 4
            line_bot = sy + step_h + step_h // 2 - cr - 4
            if line_bot > line_top:
                draw.line([circle_cx, line_top, circle_cx, line_bot],
                          fill=scheme["primary"], width=2)

        lines = _wrap_px(step, f_step, text_max_w)
        total_h = len(lines) * line_h - 5
        text_sy = cy - total_h // 2
        for li, line in enumerate(lines):
            draw.text((text_x, text_sy + li * line_h), line,
                      fill=scheme["text"], font=f_step, anchor="lt")

    return _add_branding(img, scheme, handle)


# ── STAT CALLOUT ─────────────────────────────────────────────────────────────

def _render_stat_callout(spec: dict, scheme: dict, handle: str) -> Image.Image:
    data = spec.get("data", {})
    stat = str(data.get("stat", "?"))
    context = str(data.get("context", ""))
    title = spec.get("title", "Did You Know?")
    sub = spec.get("subtitle") or ""

    img, draw = _new_canvas(scheme)
    _draw_header(draw, title, sub, scheme)

    inset = 50
    accent_w = 6
    text_x0 = inset + accent_w + 40
    text_x1 = IMG_W - inset - accent_w - 40
    text_max_w = text_x1 - text_x0

    bar_top = CONTENT_TOP + 20
    bar_bot = CONTENT_BOT - 20
    draw.rectangle([inset, bar_top, inset + accent_w, bar_bot],
                   fill=scheme["primary"])
    draw.rectangle([IMG_W - inset - accent_w, bar_top,
                    IMG_W - inset, bar_bot],
                   fill=scheme["primary"])

    cx, cy_c = IMG_W // 2, (CONTENT_TOP + CONTENT_BOT) // 2
    r = min(CONTENT_H, text_max_w) // 2 - 10
    pri = _hex(scheme["primary"])
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.ellipse([cx - r, cy_c - r, cx + r, cy_c + r], fill=(*pri, 14))
    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    draw = ImageDraw.Draw(img)

    f_stat = _fit_font(FONT_BOLD, stat, text_max_w, CONTENT_H - 100,
                       start=100, minimum=28)
    stat_h = _th(stat, f_stat)
    stat_w = _tw(stat, f_stat)

    ctx_fsz = 20
    while ctx_fsz > 11:
        f_ctx = _font(FONT_REG, ctx_fsz)
        ctx_lines = _wrap_px(context, f_ctx, text_max_w)
        ctx_lh = _th("Ag", f_ctx) + 6
        ctx_total = len(ctx_lines) * ctx_lh
        block_h = stat_h + 24 + 4 + 16 + ctx_total
        if block_h <= CONTENT_H - 40:
            break
        ctx_fsz -= 1

    f_ctx = _font(FONT_REG, ctx_fsz)
    ctx_lines = _wrap_px(context, f_ctx, text_max_w)
    ctx_lh = _th("Ag", f_ctx) + 6
    ctx_total = len(ctx_lines) * ctx_lh
    block_h = stat_h + 24 + 4 + 16 + ctx_total

    block_top = max((CONTENT_TOP + CONTENT_BOT - block_h) // 2, CONTENT_TOP + 12)

    draw.text((IMG_W // 2, block_top), stat,
              fill=scheme["primary"], font=f_stat, anchor="mt")

    sep_y = block_top + stat_h + 24
    sep_hw = min(stat_w // 2 + 30, text_max_w // 2)
    draw.rectangle([IMG_W // 2 - sep_hw, sep_y,
                    IMG_W // 2 + sep_hw, sep_y + 3], fill=scheme["primary"])

    ctx_y = sep_y + 3 + 16
    for line in ctx_lines:
        draw.text((IMG_W // 2, ctx_y), line,
                  fill=scheme["secondary"], font=f_ctx, anchor="mt")
        ctx_y += ctx_lh

    return _add_branding(img, scheme, handle)


# ── NORMALIZE SPEC ───────────────────────────────────────────────────────────

def _normalize_spec(spec: dict) -> dict:
    itype = str(spec.get("type", "stat_callout")).lower().strip()
    data = spec.get("data") or {}

    for key in list(data.keys()):
        cleaned = key.lower().replace("for ", "").replace(" ", "_")
        if cleaned == itype and isinstance(data[key], dict):
            data = data[key]
            break

    for junk_key in ("comment", "footer"):
        data.pop(junk_key, None)

    spec["data"] = data
    spec["type"] = itype
    if not spec.get("title"):
        spec["title"] = "Insight"
    if not spec.get("color_scheme"):
        spec["color_scheme"] = DEFAULT_SCHEME
    return spec


# ── PUBLIC ENTRY POINT ───────────────────────────────────────────────────────

def generate_infographic(
    infographic_spec: Optional[dict],
    fallback_topic: str = "Insight",
    output_path: str = OUTPUT_PATH,
    handle: str = "@Bot",
) -> Optional[str]:
    """
    Render a 1200x675 infographic PNG from the AI's spec.
    Returns absolute path to saved PNG, or None on failure.
    """
    if not infographic_spec:
        logger.warning("No infographic spec — using fallback stat_callout.")
        infographic_spec = {
            "type": "stat_callout",
            "color_scheme": DEFAULT_SCHEME,
            "title": "Daily Tip",
            "subtitle": None,
            "data": {
                "stat": "Start Today",
                "context": "The best time to start was yesterday. The second best time is now.",
            },
        }

    infographic_spec = _normalize_spec(infographic_spec)

    itype = infographic_spec["type"]
    scheme = _get_scheme(infographic_spec.get("color_scheme", DEFAULT_SCHEME))

    logger.info(f"Rendering infographic: type={itype}")

    try:
        if itype == "bar_chart":
            img = _render_bar_chart(infographic_spec, scheme, handle)
        elif itype == "comparison_table":
            img = _render_comparison_table(infographic_spec, scheme, handle)
        elif itype == "step_diagram":
            img = _render_step_diagram(infographic_spec, scheme, handle)
        else:
            if itype != "stat_callout":
                logger.warning(f"Unknown type '{itype}' — using stat_callout.")
            img = _render_stat_callout(infographic_spec, scheme, handle)

        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        img.save(output_path, "PNG", optimize=True)
        logger.info(f"Infographic saved: {output_path} ({img.size[0]}x{img.size[1]})")
        return output_path

    except Exception as e:
        logger.error(f"Infographic generation failed: {type(e).__name__}: {e}",
                     exc_info=True)
        return None

"""Pixel-accurate Russian text width calculator, overflow detector & preview mockup renderer.

Uses the actual patched Cyrillic fonts in `fonts/cyrillic/fnt{2,3,4,5}_ru.bin`.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import sh2_font
import sh2_codec

_FONT_CACHE: dict[str, sh2_font.PrefixedFont] = {}


def load_font(name: str = "fnt5") -> sh2_font.PrefixedFont:
    if name not in _FONT_CACHE:
        path = os.path.join(os.path.dirname(__file__), "..", "fonts", "cyrillic", f"{name}_ru.bin")
        with open(path, "rb") as f:
            _FONT_CACHE[name] = sh2_font.PrefixedFont(f.read())
    return _FONT_CACHE[name]


def measure_line_px(text: str, font_name: str = "fnt5", scale_x: int = 1) -> int:
    """Measure rendered horizontal width in PS2 screen pixels (640px wide screen)."""
    fnt = load_font(font_name)
    cleaned = sh2_codec.strip_control_codes(text)
    raw = sh2_codec.encode_ru(cleaned, strict=False)
    total = 0
    for b in raw:
        try:
            lp, w, _ = fnt.get_glyph(b)
        except KeyError:
            w = 6
        if b == 0x20:
            total += max(4, w // 2) * scale_x
        else:
            total += (w + 1) * scale_x
    return total


def check_box_fit(text: str, font_name: str = "fnt5", max_width_px: int = 500, max_lines: int = 3) -> tuple[bool, list[int]]:
    lines = text.split("$")
    widths = [measure_line_px(line, font_name) for line in lines]
    ok = len(lines) <= max_lines and all(w <= max_width_px for w in widths)
    return ok, widths


def render_box(dr, x: int, y: int, w: int, h: int, title: str | None, lines: list[str], font_name: str = "fnt5"):
    dr.rounded_rectangle([x, y, x + w, y + h], radius=8, fill=(22, 24, 42, 235), outline=(185, 165, 120), width=2)
    fnt = load_font(font_name)
    shades = [None, (110, 110, 125), (180, 180, 195), (255, 255, 255)]
    def draw_str(tx, ty, s, tint=None):
        raw = sh2_codec.encode_ru(sh2_codec.strip_control_codes(s))
        cx = tx
        for b in raw:
            lp, gw, grid = fnt.get_glyph(b)
            if b == 0x20:
                cx += max(4, gw // 2)
                continue
            for py in range(fnt.h):
                for px in range(gw):
                    v = grid[py][px]
                    if v:
                        col = tint if (tint and v == 3) else shades[v]
                        dr.point((cx + px, ty + py), fill=col)
            cx += gw + 1
    ty = y + 14
    if title:
        draw_str(x + 18, ty - 2, title, tint=(245, 210, 120))
        ty += fnt.h + 10
    for line in lines:
        draw_str(x + 22, ty, line)
        ty += fnt.h + 6


def render_smoke_preview(out_png: str = "screenshots/preview_smoke.png"):
    from PIL import Image, ImageDraw
    os.makedirs(os.path.dirname(out_png), exist_ok=True)
    im = Image.new("RGB", (640, 448), (18, 16, 26))
    dr = ImageDraw.Draw(im)
    # Subtle gradient background
    for y in range(448):
        c = 14 + y // 24
        dr.line([(0, y), (640, y)], fill=(c, c - 2, c + 10))
    # Menu bar preview (fnt2)
    render_box(dr, 28, 22, 584, 72, None, ["«Shadow Hearts: Covenant» — Новая игра / Продолжить"], font_name="fnt2")
    # Battle / system status (fnt4)
    render_box(dr, 28, 108, 584, 76, None, ["Кольцо Суда | ОЗ: 420/420 | ОМ: 118 | ОР: 16"], font_name="fnt4")
    # Field dialogue box (fnt5)
    render_box(dr, 28, 198, 584, 134, "Юрий Хьюга", [
        "Неужели всё началось снова…",
        "Карин, держись за мной! Эти твари",
        "не отступят, пока мы не дойдём до башни."
    ], font_name="fnt5")
    # Cutscene subtitle preview (fnt3)
    fnt3 = load_font("fnt3")
    sub = "1915 год, ранняя весна. Мир охвачен бурей…"
    sw = measure_line_px(sub, "fnt3")
    sx = (640 - sw) // 2
    shades = [None, (110, 110, 125), (180, 180, 195), (255, 255, 255)]
    cx = sx
    for b in sh2_codec.encode_ru(sub):
        lp, gw, grid = fnt3.get_glyph(b)
        if b == 0x20:
            cx += max(4, gw // 2)
            continue
        for py in range(fnt3.h):
            for px in range(gw):
                v = grid[py][px]
                if v:
                    dr.point((cx + px, 368 + py), fill=shades[v])
        cx += gw + 1
    im.save(out_png)
    print(f"Saved preview mockup: {out_png} ({im.size})")


if __name__ == "__main__":
    render_smoke_preview()

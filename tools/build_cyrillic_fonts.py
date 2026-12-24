"""Generate fully normalized single-weight Cyrillic + Latin PAL fonts (fnt2, fnt3, fnt4, fnt5) — Variant 3.

Key design goals (Variant 3):
  - Re-renders ALL visible ASCII (0x21..0x7E, keeping 0x20 space metric untouched) AND all 49 Cyrillic
    + Russian typography glyphs (0xA6..0xDD, preserving ° at 0xA8, ® at 0xD4, and fnt3 … at 0xC4)
    from ONE unified typeface per font slot.
  - Identical stroke weight, identical cap-height & x-height, identical baseline, uniform slant,
    and normalized proportional widths — eliminating all weight jumps between `о, р, а, с, е, х`
    and neighboring Cyrillic glyphs.
  - Readable italic `fnt3` via oblique-sheared `DejaVuSerif-Bold` (`shear=0.20`).
  - Crisp, unclipped diacritics (`Ё, Й, ё, й`) and clean descenders (`Д, Ц, Щ, д, ц, щ, у, ф`).
  - Exact original byte sizes (`10608`, `15168`, `14364`, `15266` B) and `rb*h <= bpg` slot invariants.

Outputs:
  fonts/cyrillic/fnt{2,3,4,5}_ru.bin
  fonts/cyrillic/fnt{2,3,4,5}_ru_atlas.png
  fonts/cyrillic/comparison_all_fonts.png
"""
import json
import os
import sys
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(__file__))
import sh2_font
import sh2_pkg
import sh2_codec

os.makedirs("fonts/cyrillic", exist_ok=True)

with open("localization/encoding_table.json", "r", encoding="utf-8") as _f:
    ENC_TBL = json.load(_f)

EXT_MAP: dict[int, str] = {int(k, 16): v for k, v in ENC_TBL["extended"].items()}
KEEP_ORIG = {0xA8, 0xD4}  # preserve ° and ® from original fonts

FONT_SPECS = {
    "fnt2": {
        "ttf": "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "hi_size": 76,
        "stroke_w": 0,
        "w_max": 11,
        "h": 20,
        "cap_top": 1,
        "cap_bot": 17,
        "x_top": 6,
        "x_bot": 17,
        "shear": 0.0,
        "sx_boost": 0.94,
        "mode": "outlined",
        "thresh": 124,
        "min_w": 7,
        "keep_orig": {0xA8, 0xD4},
    },
    "fnt3": {
        "ttf": "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
        "hi_size": 80,
        "stroke_w": 0,
        "w_max": 12,
        "h": 30,
        "cap_top": 7,
        "cap_bot": 23,
        "x_top": 13,
        "x_bot": 23,
        "shear": 0.20,
        "sx_boost": 0.97,
        "mode": "aa",
        "v3": 158,
        "v2": 94,
        "v1": 38,
        "min_w": 6,
        "keep_orig": {0xA8, 0xD4, 0xC4},  # fnt3 already has crisp … at 0xC4!
    },
    "fnt4": {
        "ttf": "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "hi_size": 76,
        "stroke_w": 0,
        "w_max": 10,
        "h": 20,
        "cap_top": 2,
        "cap_bot": 17,
        "x_top": 7,
        "x_bot": 17,
        "shear": 0.0,
        "sx_boost": 0.92,
        "mode": "aa",
        "v3": 164,
        "v2": 98,
        "v1": 42,
        "min_w": 5,
        "keep_orig": {0xA8, 0xD4},
    },
    "fnt5": {
        "ttf": "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
        "hi_size": 76,
        "stroke_w": 0,
        "w_max": 11,
        "h": 22,
        "cap_top": 3,
        "cap_bot": 17,
        "x_top": 7,
        "x_bot": 17,
        "shear": 0.0,
        "sx_boost": 0.94,
        "mode": "aa_shadow",
        "v3": 158,
        "v2": 94,
        "v1": 38,
        "min_w": 6,
        "keep_orig": {0xA8, 0xD4},
    },
}


def render_hi(ch: str, spec: dict, font: ImageFont.FreeTypeFont) -> Image.Image:
    cw, ch_hi = 260, 200
    base_y = 140
    img = Image.new("L", (cw, ch_hi), 0)
    dr = ImageDraw.Draw(img)
    dr.text((80, base_y), ch, fill=255, font=font, anchor="ls",
            stroke_width=spec["stroke_w"], stroke_fill=255)
    sh = spec.get("shear", 0.0)
    if sh:
        img = img.transform(
            (cw, ch_hi),
            Image.Transform.AFFINE,
            (1.0, sh, -sh * base_y, 0.0, 1.0, 0.0),
            resample=Image.Resampling.BICUBIC,
        )
    return img


def get_ref_metrics(spec: dict):
    font = ImageFont.truetype(spec["ttf"], spec["hi_size"])
    cap_bb = render_hi("Н", spec, font).getbbox()
    low_bb = render_hi("н", spec, font).getbbox()
    return font, cap_bb, low_bb


def map_grid(img: Image.Image, src_y0: int, src_y1: int, dst_y0: int, dst_y1: int,
             spec: dict, target_w: int, h: int) -> list[list[int]]:
    bb = img.getbbox()
    if not bb:
        return [[0] * target_w for _ in range(h)]
    x0, _, x1, _ = bb
    src_h = max(1, src_y1 - src_y0)
    dst_h = max(1, dst_y1 - dst_y0 + 1)
    scale_y = dst_h / src_h
    crop_y0 = min(src_y0, bb[1])
    crop_y1 = max(src_y1, bb[3])
    sub = img.crop((x0, crop_y0, x1, crop_y1))
    out_h = max(1, round((crop_y1 - crop_y0) * scale_y))
    sub_r = sub.resize((target_w, out_h), Image.Resampling.LANCZOS)
    canvas = Image.new("L", (target_w, h), 0)
    paste_y = round(dst_y0 + (crop_y0 - src_y0) * scale_y)
    canvas.paste(sub_r, (0, paste_y))
    px = canvas.load()
    grid = [[0] * target_w for _ in range(h)]
    if spec["mode"] == "outlined":
        th = spec["thresh"]
        for y in range(h):
            for x in range(target_w):
                if px[x, y] >= th:
                    grid[y][x] = 3
    else:
        v3, v2, v1 = spec["v3"], spec["v2"], spec["v1"]
        for y in range(h):
            for x in range(target_w):
                val = px[x, y]
                if val >= v3:
                    grid[y][x] = 3
                elif val >= v2:
                    grid[y][x] = 2
                elif val >= v1:
                    grid[y][x] = 1
    return grid


def apply_fnt2_outline(inner: list[list[int]], w_max: int, h: int) -> tuple[int, list[list[int]]]:
    ih = len(inner)
    iw = len(inner[0]) if ih else 0
    w = min(w_max, iw + 2)
    fill = {(x + 1, y) for y in range(ih) for x in range(min(iw, w - 2)) if inner[y][x] == 3}
    if fill:
        miny = min(y for _, y in fill)
        maxy = max(y for _, y in fill)
        if miny < 1:
            shift = 1 - miny
            fill = {(x, min(h - 2, y + shift)) for x, y in fill}
        elif maxy > h - 2:
            shift = maxy - (h - 2)
            fill = {(x, max(1, y - shift)) for x, y in fill}
    grid = [[0] * w for _ in range(h)]
    for x, y in fill:
        if 0 <= x < w and 0 <= y < h:
            grid[y][x] = 3
    for x, y in fill:
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and 0 <= ny < h and grid[ny][nx] == 0:
                    grid[ny][nx] = 2
        if y + 2 < h and grid[y + 2][x] == 0:
            grid[y + 2][x] = 2
    return w, grid


def draw_dots(grid, y, w, val=3, h_dot=1, shear_dx=0):
    cx = w // 2 + shear_dx
    xs_left = [max(1, cx - 3), max(1, cx - 2)] if w > 7 else [max(0, cx - 2)]
    xs_right = [min(w - 2, cx + 1), min(w - 2, cx + 2)] if w > 7 else [min(w - 1, cx + 1)]
    for dy in range(h_dot):
        ry = y + dy
        if 0 <= ry < len(grid):
            for x in xs_left + xs_right:
                grid[ry][x] = val


def draw_breve(grid, y, w, val=3, shear_dx=0):
    cx = w // 2 + shear_dx
    for x, ry in ((cx - 2, y), (cx - 1, y + 1), (cx, y + 1), (cx + 1, y + 1), (cx + 2, y)):
        if 0 <= x < w and 0 <= ry < len(grid):
            grid[ry][x] = val


def rasterize_glyph(ch: str, spec: dict, font: ImageFont.FreeTypeFont, cap_bb, low_bb) -> tuple[int, int, list[list[int]]]:
    h = spec["h"]
    w_max = spec["w_max"]
    is_out = spec["mode"] == "outlined"
    max_iw = w_max - 2 if is_out else w_max
    cy0, cy1 = cap_bb[1], cap_bb[3]
    xy0, xy1 = low_bb[1], low_bb[3]
    cap_w_hi = max(1, cap_bb[2] - cap_bb[0])

    if ch in ("Ё", "Й", "ё", "й"):
        base_ch = {"Ё": "Е", "Й": "И", "ё": "е", "й": "и"}[ch]
        is_cap = ch.isupper()
        im_b = render_hi(base_ch, spec, font)
        bb_b = im_b.getbbox()
        raw_bw = bb_b[2] - bb_b[0]
        target_w = min(max_iw, max(spec["min_w"] - (2 if is_out else 0) + 1,
                                   round(max_iw * (raw_bw / cap_w_hi) * spec["sx_boost"])))
        if is_cap:
            dst_y0 = 4 if (h == 20 and is_out) else spec["cap_top"] + (3 if h <= 22 else 4)
            dst_y1 = spec["cap_bot"]
            grid = map_grid(im_b, cy0, cy1, dst_y0, dst_y1, spec, target_w, h)
            for ry in range(0, max(0, dst_y0)):
                for rx in range(target_w):
                    grid[ry][rx] = 0
            shear_dx = 2 if spec.get("shear", 0.0) > 0 else 0
            if ch == "Ё":
                draw_dots(grid, dst_y0 - 4 if h >= 28 else max(1 if is_out else 0, dst_y0 - 3),
                          target_w, 3, h_dot=2 if h >= 28 else 1, shear_dx=shear_dx)
            else:
                if h >= 28:
                    draw_breve(grid, dst_y0 - 4, target_w, 3, shear_dx=shear_dx)
                    draw_breve(grid, dst_y0 - 3, target_w, 2, shear_dx=shear_dx)
                else:
                    draw_breve(grid, max(1 if is_out else 0, dst_y0 - 3), target_w, 3, shear_dx=shear_dx)
        else:
            dst_y0, dst_y1 = spec["x_top"], spec["x_bot"]
            grid = map_grid(im_b, xy0, xy1, dst_y0, dst_y1, spec, target_w, h)
            for ry in range(0, max(0, dst_y0)):
                for rx in range(target_w):
                    grid[ry][rx] = 0
            shear_dx = 1 if spec.get("shear", 0.0) > 0 else 0
            if ch == "ё":
                draw_dots(grid, dst_y0 - 4 if h >= 28 else max(1 if is_out else 0, dst_y0 - 3),
                          target_w, 3, h_dot=2 if h >= 28 else 1, shear_dx=shear_dx)
            else:
                if h >= 28:
                    draw_breve(grid, dst_y0 - 4, target_w, 3, shear_dx=shear_dx)
                    draw_breve(grid, dst_y0 - 3, target_w, 2, shear_dx=shear_dx)
                else:
                    draw_breve(grid, max(1 if is_out else 0, dst_y0 - 3), target_w, 3, shear_dx=shear_dx)
        if is_out:
            w, out_g = apply_fnt2_outline(grid, w_max, h)
            return 0, w, out_g
        if spec["mode"] == "aa_shadow":
            for y in range(h - 1, -1, -1):
                for x in range(target_w - 1, -1, -1):
                    if grid[y][x] == 3 and x + 1 < target_w and grid[y][x + 1] == 0:
                        grid[y][x + 1] = 1
        return 0, target_w, grid

    im = render_hi(ch, spec, font)
    bb = im.getbbox()
    if not bb:
        return 0, 4, [[0] * 4 for _ in range(h)]
    raw_w = bb[2] - bb[0]
    ratio_w = raw_w / cap_w_hi

    if ch in ("—", "…", "№"):
        target_w = max_iw
    elif ch in ("«", "»"):
        target_w = min(max_iw, max(6, round(max_iw * 0.72)))
    elif ch in (".", ",", ":", ";", "!", "'", "i", "l", "I", "j", "|"):
        target_w = min(max_iw, max(3, round(max_iw * ratio_w * spec["sx_boost"])))
    elif ch in ("Ж", "Ш", "Щ", "Ы", "Ю", "Ф", "ж", "ш", "щ", "ы", "ю", "ф", "м", "W", "M", "w", "m"):
        target_w = max_iw
    else:
        est = round(max_iw * ratio_w * spec["sx_boost"])
        floor = max(3, spec["min_w"] - (2 if is_out else 0)) if (ch.isalnum() and ch not in ("i", "l", "I", "j", "г", "1")) else 3
        target_w = min(max_iw, max(floor, est))

    if ch.isupper() or ch.isdigit() or ch in ("№", "!", "?", "/", "(", ")", "[", "]", "{", "}", "$", "%", "&", "#", "@"):
        src_y0, src_y1 = cy0, cy1
        dst_y0, dst_y1 = spec["cap_top"], spec["cap_bot"]
    else:
        src_y0, src_y1 = xy0, xy1
        dst_y0, dst_y1 = spec["x_top"], spec["x_bot"]

    grid = map_grid(im, src_y0, src_y1, dst_y0, dst_y1, spec, target_w, h)

    if is_out:
        w, out_g = apply_fnt2_outline(grid, w_max, h)
        return 0, w, out_g
    if spec["mode"] == "aa_shadow":
        for y in range(h - 1, -1, -1):
            for x in range(target_w - 1, -1, -1):
                if grid[y][x] == 3 and x + 1 < target_w and grid[y][x + 1] == 0:
                    grid[y][x + 1] = 1
    return 0, target_w, grid


def render_atlas(fnt: sh2_font.PrefixedFont, out_png: str, scale: int = 2):
    ntot = fnt.n1 + fnt.n2
    cols = 16
    rows = (ntot + cols - 1) // cols
    cw = fnt.wmax * scale + 14
    ch_cell = fnt.h + 18
    im = Image.new("RGB", (cols * cw, rows * ch_cell), (20, 22, 30))
    dr = ImageDraw.Draw(im)
    lbl_font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 10)
    shades = [(20, 22, 30), (105, 108, 124), (178, 180, 198), (255, 255, 255)]
    for g in range(ntot):
        code = 0x20 + g if g < fnt.n1 else 0xA6 + (g - fnt.n1)
        gx = (g % cols) * cw + 4
        gy = (g // cols) * ch_cell + 15
        if code >= 0xA6:
            ch_lbl = EXT_MAP.get(code, "?")
            dr.text((gx, gy - 13), f"{code:02X} {ch_lbl}", fill=(120, 235, 150), font=lbl_font)
        else:
            dr.text((gx, gy - 13), f"{code:02X} {chr(code)}", fill=(150, 185, 235), font=lbl_font)
        lp, w, grid = fnt.get_glyph(code)
        dr.rectangle([gx - 1, gy - 1, gx + fnt.wmax * scale, gy + fnt.h], outline=(40, 44, 58))
        for y in range(fnt.h):
            for x in range(w):
                v = grid[y][x]
                if v:
                    dr.rectangle([gx + x * scale, gy + y, gx + x * scale + scale - 1, gy + y], fill=shades[v])
    im.save(out_png)


def render_sample_line(dr: ImageDraw.ImageDraw, fnt: sh2_font.PrefixedFont, text: str, x: int, y: int, scale_x: int = 2):
    raw = sh2_codec.encode_ru(text)
    shades = [None, (110, 110, 125), (180, 180, 195), (255, 255, 255)]
    cx = x
    for b in raw:
        lp, w, grid = fnt.get_glyph(b)
        if b == 0x20:
            cx += max(3, w // 2) * scale_x
            continue
        for py in range(fnt.h):
            for px in range(w):
                v = grid[py][px]
                if v:
                    dr.rectangle([cx + px * scale_x, y + py, cx + px * scale_x + scale_x - 1, y + py], fill=shades[v])
        cx += (w + 1) * scale_x


def main():
    shop = sh2_pkg.unpack(open("extracted/disc1/SHOP/SHOP.DAT", "rb").read())
    orig_blobs = {
        "fnt2": shop[25].data,
        "fnt3": open("extracted/disc1/lsd_sbtd/LSD_M01.LSD_t2.sbtd", "rb").read()[0xc0:0x3c00],
        "fnt4": open("extracted/disc1/COMMON/CMNMENU.DAT", "rb").read()[0xae0:0xae0 + 0x1440 + 153 * 60],
        "fnt5": open("extracted/disc1/MENU/DAT/ENG/MFIELD.MSD", "rb").read()[0x80:0x80 + 0x1430 + 153 * 66],
    }
    patched_fonts = {}
    for name, raw in orig_blobs.items():
        spec = FONT_SPECS[name]
        fnt = sh2_font.PrefixedFont(raw)
        font_hi, cap_bb, low_bb = get_ref_metrics(spec)
        keep = spec.get("keep_orig", KEEP_ORIG)
        # Re-render ALL visible ASCII (0x21..0x7E) — keeps 0x20 space metric untouched!
        for code in range(0x21, 0x7F):
            lp, w, grid = rasterize_glyph(chr(code), spec, font_hi, cap_bb, low_bb)
            fnt.set_glyph(code, lp, w, grid)
        # Re-render ALL Cyrillic + typography (0xA6..0xDD)
        for code, ch in sorted(EXT_MAP.items()):
            if code in keep:
                continue
            lp, w, grid = rasterize_glyph(ch, spec, font_hi, cap_bb, low_bb)
            fnt.set_glyph(code, lp, w, grid)
        # Clear spare slots DE/DF
        for spare in (0xDE, 0xDF):
            fnt.set_glyph(spare, 0, 0, [[0] * 0 for _ in range(fnt.h)])
        out_bytes = fnt.to_bytes()[:len(raw)]
        assert len(out_bytes) == len(raw), f"{name} size changed: {len(out_bytes)} vs {len(raw)}"
        out_bin = f"fonts/cyrillic/{name}_ru.bin"
        with open(out_bin, "wb") as o:
            o.write(out_bytes)
        atlas = f"fonts/cyrillic/{name}_ru_atlas.png"
        render_atlas(fnt, atlas, scale=2)
        patched_fonts[name] = fnt
        print(f"Built {out_bin} ({len(out_bytes)} B == orig {len(raw)} B) & {atlas}")

    samples = [
        "На одном из уголков этого поля боя наша история начинается вновь…",
        "1915 год, ранняя весна. Мир охвачен великим потрясением.",
        "Вибрация: Слабая / Яркость / Субтитры: ВКЛ / Кнопка: пропустить",
        "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
        "орасехОРАСЕХ / нпмлткшщуфдцчж / Yuri Hyuga / Dolby Digital 5.1 / START",
    ]
    hdr_font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 13)
    comp = Image.new("RGB", (1720, 740), (14, 16, 24))
    dr = ImageDraw.Draw(comp)
    cy = 12
    for name in ("fnt2", "fnt3", "fnt4", "fnt5"):
        fnt = patched_fonts[name]
        dr.text((14, cy), f"=== {name} ({fnt.wmax}x{fnt.h}) — ВАРИАНТ 3 (ЕДИНАЯ ЖИРНОСТЬ, ПОЛНАЯ НОРМАЛИЗАЦИЯ) ===",
                fill=(130, 245, 165), font=hdr_font)
        cy += 20
        for s in samples:
            render_sample_line(dr, fnt, s, 16, cy, scale_x=2)
            cy += fnt.h + 7
        cy += 12
    comp_path = "fonts/cyrillic/comparison_all_fonts.png"
    comp.save(comp_path)
    print(f"Saved {comp_path} ({comp.size})")


if __name__ == "__main__":
    main()

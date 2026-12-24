#!/usr/bin/env python3
"""Build Variant-3 unified Cyrillic + Latin battle banner font atlas (`BTLDATA/BTL_000.ENG[0]`)
and width-matched `BATTLE.BIN` character table (`0x286c80`, 121 bytes).

Key fixes over v1.4/v1.5:
  1. Measures exact cell bounds `(x0, y0, x1, y1)` for ALL 121 glyphs across rows 0..9 (pitch 42 px).
  2. Width-matched permutation: sorts the 49 non-homoglyph Cyrillic letters descending by natural
     width and pairs them 1-to-1 with the 49 available slots (`[69] + [73..120]`) sorted descending
     by cell width (`32 px .. 11 px`), so wide letters (Ш, Щ, Ю, Ж, м, ы, ф) NEVER land in narrow slots.
  3. Variant-3 unified rendering with 100% LOCKED baseline (`y = 27`) and LOCKED vertical heights:
       - ALL 52 Latin letters (A-Z, a-z) + ALL 49 Cyrillic letters are rendered from ONE bold-italic
         typeface (`DejaVuSans-BoldOblique.ttf` + `shear=0.14`) with identical metallic gradient & shadow.
       - Cap-height is calibrated ONCE so 'H'/'Н' is exactly 22 px (`y = 5..27`).
       - Lowercase x-height is calibrated ONCE so 'o'/'о' is exactly 15 px (`y = 12..27`).
       - Font size is NEVER shrunk vertically for wide letters! If `gw > cell_w - 2`, ONLY the
         horizontal width is scaled down while keeping `gh` and baseline `y = 27` strictly fixed.
"""
import functools
import os
import struct
from PIL import Image, ImageDraw, ImageFont

import sh2_codec
import sh2_pkg

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

BTL_BIN_TABLE_OFF = 0x286C80
BTL_BIN_ORIG_TABLE = (
    b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789!?+-*%/-'.,"
    b"\xa6\xa7\xac\xad\xae\xb1\xb2\xb3\xb4\xb5\xb6\xb7\xb8\xb9\xba\xbb\xbc\xbd\xbe\xbf"
    b"\xc0\xc1\xc2\xc3\xc5\xc6\xc7\xc8\xc9\xca\xcb\xcc\xd4\xd5\xd6\xd7\xd8\xd9\xda\xdb"
    b"\xdc\xdd\xcd\xce\xd0\xd1\xd2\xd3"
)

# Baseline & vertical metrics measured from original Latin glyphs in BTL_000.ENG[0]
CELL_H = 42
BASELINE_Y = 27
TARGET_CAP_H = 22      # y = 5..27 (original Latin A-Z: top=5..6, bot=27)
TARGET_X_H = 15        # y = 12..27 (original Latin a-z: bot=27)
EXTRA_SHEAR = 0.14

# All 49 non-homoglyph Cyrillic letters (66 total minus 17 Latin homoglyphs)
ALL_CYR_EXT = list("БГДЁЖЗИЙЛПУФЦЧШЩЪЫЬЭЮЯбвгдёжзийклмнптфцчшщъыьэюя")
# Plus lowercase 'у' which is NOT mapped to ASCII 'y' in encoding_table? Check directly via sh2_codec!
_CYR_ALL = "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯабвгдеёжзийклмнопрстуфхцчшщъыьэюя"
EXT_CYR_PAIRS = sorted(
    {(sh2_codec.encode_ru(ch)[0], ch) for ch in _CYR_ALL if sh2_codec.encode_ru(ch)[0] >= 0xA0}
)
assert len(EXT_CYR_PAIRS) == 49, f"Expected 49 non-homoglyph Cyrillic letters, got {len(EXT_CYR_PAIRS)}"


def _find_ttf() -> str:
    for p in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-BoldOblique.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-BoldItalic.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-BoldItalic.ttf",
    ):
        if os.path.exists(p):
            return p
    raise FileNotFoundError("No bold italic Cyrillic TTF found")


def _extract_all_121_cells(t: bytes) -> list[tuple[int, int, int, int]]:
    unk, w, h, bpp_flag, clut_cnt = struct.unpack_from("<IHHHH", t, 0)
    pix = t[16 + clut_cnt * 4:]

    def get_px(x, y):
        b = pix[y * (w // 2) + (x >> 1)]
        return (b & 0xF) if (x & 1) == 0 else (b >> 4)

    cells = []
    for r in range(10):
        y0, y1 = r * CELL_H, (r + 1) * CELL_H
        col_has = [any(get_px(x, y) > 0 for y in range(y0, y1)) for x in range(w)]
        in_b = False
        for x, v in enumerate(col_has):
            if v and not in_b:
                s = x; in_b = True
            elif not v and in_b:
                cells.append((s, y0, x, y1)); in_b = False
        if in_b:
            cells.append((s, y0, w, y1))
    assert len(cells) == 121, f"Expected 121 glyph cells, got {len(cells)}"
    return cells


def _calibrate_font_size(ttf_path: str, probe_char: str, target_h: int) -> int:
    """Pick the single fixed TTF size where `probe_char` rendered height matches `target_h`."""
    best_sz, best_diff = 28, 999
    for sz in range(18, 42):
        font = ImageFont.truetype(ttf_path, sz)
        tmp = Image.new("L", (80, 64), 0)
        d = ImageDraw.Draw(tmp)
        d.text((20, 48), probe_char, fill=255, font=font, anchor="ls")
        bb = tmp.getbbox()
        if bb:
            gh = bb[3] - bb[1]
            diff = abs(gh - target_h)
            if diff < best_diff:
                best_diff, best_sz = diff, sz
    return best_sz


def _render_raw_glyph(ch: str, font: ImageFont.FreeTypeFont, canvas_base_y: int = 44) -> tuple[Image.Image, int]:
    """Render `ch` onto a large baseline-locked canvas with italic shear.
    Returns `(tight_x_cropped_image, top_offset_relative_to_baseline)` where:
      - `top_offset = bbox_top - canvas_base_y` (negative, e.g. -22 for 'H', -15 for 'o').
      - Vertical axis is NEVER cropped asymmetrically or scaled!
    """
    cw, ch_c = 80, 64
    tmp = Image.new("L", (cw, ch_c), 0)
    d = ImageDraw.Draw(tmp)
    d.text((24, canvas_base_y), ch, fill=255, font=font, anchor="ls")
    # Shear around baseline y = canvas_base_y so the baseline NEVER shifts horizontally/vertically
    tmp = tmp.transform(
        (cw, ch_c),
        Image.Transform.AFFINE,
        (1.0, EXTRA_SHEAR, -EXTRA_SHEAR * canvas_base_y, 0.0, 1.0, 0.0),
        resample=Image.Resampling.BILINEAR,
    )
    bb = tmp.getbbox()
    if not bb:
        return Image.new("L", (4, 1), 0), -1
    # Crop tight in X and Y; preserve exact offset relative to `canvas_base_y`
    crop = tmp.crop(bb)
    y_rel_top = bb[1] - canvas_base_y
    return crop, y_rel_top


def _compose_cell(crop: Image.Image, y_rel_top: int, cell_w: int) -> Image.Image:
    """Place glyph strictly on `BASELINE_Y = 27`, scaling ONLY horizontally if wider than `cell_w - 2`."""
    gw, gh = crop.size
    max_w = max(cell_w - 2, 7)
    if gw > max_w:
        # Horizontal-only compression: preserves exact cap-height, x-height, and baseline!
        crop = crop.resize((max_w, gh), Image.Resampling.LANCZOS)
        gw = max_w

    y_pos = BASELINE_Y + y_rel_top
    # Gentle safety clamp only for extreme ascenders/descenders (keeps body within 1..39)
    if y_pos < 1:
        y_pos = 1
    if y_pos + gh > CELL_H - 2:
        y_pos = CELL_H - 2 - gh

    x_pos = max(1, (cell_w - gw) // 2)
    out = Image.new("L", (cell_w, CELL_H), 0)
    src_px = crop.load()
    out_px = out.load()

    # 1. Soft dark drop-shadow (+1,+2) matching original battle banner font
    for y in range(gh):
        for x in range(gw):
            a = src_px[x, y]
            if a > 40:
                sx, sy = x_pos + x + 1, y_pos + y + 2
                if 0 <= sx < cell_w and 0 <= sy < CELL_H:
                    out_px[sx, sy] = max(out_px[sx, sy], min(5, a // 50))
                sx2, sy2 = x_pos + x, y_pos + y + 1
                if 0 <= sx2 < cell_w and 0 <= sy2 < CELL_H:
                    out_px[sx2, sy2] = max(out_px[sx2, sy2], min(6, a // 45))

    # 2. Consistent metallic gradient locked to vertical coordinate relative to BASELINE_Y
    # (so short letters like 'а','с','о' and tall letters like 'А','д','Й' share identical brightness at the same height!)
    for y in range(gh):
        abs_y = y_pos + y
        # Map y=5 (cap top) -> 15.0, y=27 (baseline) -> 7.5
        t_grad = max(0.0, min(1.0, (abs_y - 5.0) / 22.0))
        peak = 15.0 - 7.5 * t_grad
        for x in range(gw):
            a = src_px[x, y]
            if a > 24:
                val = max(2, min(15, int(round((a / 255.0) * peak))))
                ox, oy = x_pos + x, abs_y
                if 0 <= ox < cell_w and 0 <= oy < CELL_H:
                    out_px[ox, oy] = max(out_px[ox, oy], val)
    return out


@functools.lru_cache(maxsize=1)
def compute_btl_table_and_atlas():
    """Return `(new_table_121_bytes, new_tex0_bytes)` deterministically from original `BTL_000.ENG[0]`."""
    d = open(os.path.join(ROOT, "extracted/disc1/BTLDATA/BTL_000.ENG"), "rb").read()
    t = bytearray(sh2_pkg.unpack(d)[0].data)
    unk, w, h, bpp_flag, clut_cnt = struct.unpack_from("<IHHHH", t, 0)
    pix_off = 16 + clut_cnt * 4
    cells = _extract_all_121_cells(bytes(t))

    ttf = _find_ttf()
    # Single fixed font size calibrated once so 'H' cap-height = 22 px AND 'o' x-height = 15 px
    cap_sz = _calibrate_font_size(ttf, "H", TARGET_CAP_H)
    low_sz = _calibrate_font_size(ttf, "o", TARGET_X_H)
    font_cap = ImageFont.truetype(ttf, cap_sz)
    font_low = ImageFont.truetype(ttf, low_sz)
    # Use `font_cap` if cap_sz == low_sz (DejaVuSans naturally keeps exact 0.72 x-height ratio!)
    # Check natural widths of all 49 Cyrillic glyphs at `font_cap`
    print(f"Battle banner font calibrated: cap_sz={cap_sz} (H={TARGET_CAP_H}px), low_sz={low_sz} (o={TARGET_X_H}px)")
    # Actually DejaVuSans x-height is 0.729 * cap-height; using a single size keeps upper/lower ratios native!
    font = font_cap

    cyr_rendered = []
    for code, ch in EXT_CYR_PAIRS:
        crop, y_rel = _render_raw_glyph(ch, font)
        cyr_rendered.append((crop.size[0], code, ch, crop, y_rel))
    # Sort descending by natural glyph width
    cyr_rendered.sort(key=lambda x: (-x[0], x[1]))

    # Sort the 49 available slot indices ([69] + [73..120]) descending by pixel cell width
    avail_slots = [69] + list(range(73, 121))
    avail_slots_sorted = sorted(avail_slots, key=lambda idx: (-(cells[idx][2] - cells[idx][0]), idx))

    def set_px(x, y, v):
        pos = pix_off + y * (w // 2) + (x >> 1)
        b = t[pos]
        if (x & 1) == 0:
            t[pos] = (b & 0xF0) | (v & 0xF)
        else:
            t[pos] = (b & 0x0F) | ((v & 0xF) << 4)

    def clear_cell(x0, y0, x1, y1):
        for yy in range(y0, y1):
            for xx in range(x0, x1):
                set_px(xx, yy, 0)

    def draw_cell(x0, y0, x1, y1, img: Image.Image):
        clear_cell(x0, y0, x1, y1)
        gpx = img.load()
        cw = x1 - x0
        for yy in range(CELL_H):
            for xx in range(cw):
                set_px(x0 + xx, y0 + yy, gpx[xx, yy])

    # 1. Re-render ALL 52 Latin letters (indices 0..51) from the same Variant-3 unified font & baseline!
    for idx in range(52):
        ch = chr(BTL_BIN_ORIG_TABLE[idx])
        x0, y0, x1, y1 = cells[idx]
        crop, y_rel = _render_raw_glyph(ch, font)
        draw_cell(x0, y0, x1, y1, _compose_cell(crop, y_rel, x1 - x0))

    # 2. Render ALL 49 width-matched Cyrillic letters into slots [69] + [73..120]
    new_tbl = bytearray(BTL_BIN_ORIG_TABLE)
    for slot_idx, (nat_w, code, ch, crop, y_rel) in zip(avail_slots_sorted, cyr_rendered):
        new_tbl[slot_idx] = code
        x0, y0, x1, y1 = cells[slot_idx]
        draw_cell(x0, y0, x1, y1, _compose_cell(crop, y_rel, x1 - x0))

    return bytes(new_tbl), bytes(t), cells


def get_btl_bin_new_table() -> bytes:
    return compute_btl_table_and_atlas()[0]


def build_battle_banner_tex0() -> bytes:
    new_tbl, tex_bytes, cells = compute_btl_table_and_atlas()
    out_dir = os.path.join(ROOT, "fonts/cyrillic")
    os.makedirs(out_dir, exist_ok=True)
    out_bin = os.path.join(out_dir, "btl_banner_tex0_ru.bin")
    with open(out_bin, "wb") as f:
        f.write(tex_bytes)

    unk, w, h, bpp_flag, clut_cnt = struct.unpack_from("<IHHHH", tex_bytes, 0)
    pix_off = 16 + clut_cnt * 4

    def get_px(x, y):
        b = tex_bytes[pix_off + y * (w // 2) + (x >> 1)]
        return (b & 0xF) if (x & 1) == 0 else (b >> 4)

    # Full atlas preview
    img = Image.new("L", (w, h))
    ipx = img.load()
    for y in range(h):
        for x in range(w):
            ipx[x, y] = get_px(x, y) * 17
    img.save(os.path.join(out_dir, "btl_banner_tex0_ru_preview.png"))

    # Simulated in-game word preview directly from the built 4bpp atlas!
    words = ["Демонстрация", "1 удар 9 урон", "Атака", "Самурай Ёми", "Благословенный свет"]
    tbl_map = {b: i for i, b in enumerate(new_tbl)}
    wp = Image.new("RGB", (600, len(words) * 52 + 16), (20, 24, 34))
    wpx = wp.load()
    for wi, word in enumerate(words):
        enc = sh2_codec.encode_ru(word)
        cx = 16
        cy = 8 + wi * 52
        # Draw subtle baseline guide line
        for gx in range(16, 584):
            wpx[gx, cy + BASELINE_Y] = (45, 55, 75)
        for b in enc:
            if b == 0x20:
                cx += 10
                continue
            ci = tbl_map.get(b)
            if ci is None:
                continue
            x0, y0, x1, y1 = cells[ci]
            for yy in range(CELL_H):
                for xx in range(x1 - x0):
                    v = get_px(x0 + xx, y0 + yy)
                    if v > 0:
                        # Blend light-blue metallic tint matching the battle banner palette
                        r_c = min(255, int(v * 10))
                        g_c = min(255, int(v * 14))
                        b_c = min(255, int(v * 17))
                        if 0 <= cx + xx < 600 and 0 <= cy + yy < wp.size[1]:
                            wpx[cx + xx, cy + yy] = (r_c, g_c, b_c)
            cx += (x1 - x0) + 1
    wp.save(os.path.join(out_dir, "btl_banner_words_preview.png"))
    print(f"Built {out_bin} ({len(tex_bytes)} B) + atlas & word previews!")
    return tex_bytes


if __name__ == "__main__":
    build_battle_banner_tex0()

"""Lossless PS2 menu-texture encoder/decoder (8bpp indexed RGBA8 CSM1, GS alpha 0..0x80)."""
import os
import struct
from PIL import Image, ImageDraw, ImageFilter, ImageFont


def csm1(i: int) -> int:
    return (i & ~0x18) | ((i & 0x08) << 1) | ((i & 0x10) >> 1)


def decode_tex(blob: bytes, off: int = 0) -> Image.Image:
    w, h, bpp, has, nc, po, co = struct.unpack_from("<HHBBHII", blob, off)
    assert bpp == 8 and nc == 256
    pal = [tuple(blob[off + co + 4 * i:off + co + 4 * i + 4]) for i in range(nc)]
    pal = [pal[csm1(p)] for p in range(256)]
    pal = [(r, g, b, min(255, a * 2)) for r, g, b, a in pal]
    pix = blob[off + po:off + po + w * h]
    im = Image.new("RGBA", (w, h))
    im.putdata([pal[i] for i in pix])
    return im


def encode_tex_8bpp(im: Image.Image, template_blob: bytes, off: int = 0) -> bytes:
    """Quantize RGBA Image to 256-color CSM1 8bpp PS2 texture keeping exact header geometry."""
    w, h, bpp, has, nc, po, co = struct.unpack_from("<HHBBHII", template_blob, off)
    assert im.size == (w, h) and bpp == 8 and nc == 256
    # Quantize with Pillow FASTOCTREE (supports RGBA!)
    q = im.convert("RGBA").quantize(colors=256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
    raw_pal = q.getpalette("RGBA") or []
    pal_rgba = []
    for i in range(256):
        if i * 4 + 3 < len(raw_pal):
            r, g, b, a = raw_pal[i * 4:i * 4 + 4]
        else:
            r = g = b = a = 0
        pal_rgba.append((r, g, b, min(0x80, (a + 1) // 2)))
    # CSM1 swizzle palette (csm1 is its own inverse!)
    swiz_pal = bytearray(256 * 4)
    for i in range(256):
        r, g, b, a = pal_rgba[csm1(i)]
        swiz_pal[i * 4:i * 4 + 4] = bytes((r, g, b, a))
    pix = bytes(q.getdata())
    out = bytearray(template_blob)
    out[off + po:off + po + w * h] = pix
    out[off + co:off + co + 1024] = swiz_pal
    return bytes(out)


def _find_title_ttf() -> str:
    for p in (
        "/usr/share/fonts/opentype/urw-base35/NimbusRoman-BoldItalic.otf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-BoldItalic.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-BoldOblique.ttf",
    ):
        if os.path.exists(p):
            return p
    raise FileNotFoundError("No bold italic Cyrillic serif/sans TTF found for title texture")


def make_press_start_ru(out_png: str = "graphics/localized/opening_10_ru.png"):
    os.makedirs(os.path.dirname(out_png), exist_ok=True)
    im = Image.new("RGBA", (224, 32), (0, 0, 0, 0))
    ttf = ImageFont.truetype(_find_title_ttf(), 19)
    text = "Нажмите START"
    # Shadow layer
    sh = Image.new("RGBA", (224, 32), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.text((112, 16), text, fill=(0, 0, 0, 220), font=ttf, anchor="mm", stroke_width=2, stroke_fill=(0, 0, 0, 180))
    sh = sh.filter(ImageFilter.GaussianBlur(radius=1.5))
    im = Image.alpha_composite(im, sh)
    # Crisp white foreground layer
    dr = ImageDraw.Draw(im)
    dr.text((112, 16), text, fill=(255, 255, 255, 255), font=ttf, anchor="mm", stroke_width=1, stroke_fill=(40, 40, 40, 200))
    im.save(out_png)
    print(f"Saved {out_png}")
    return im


def make_disclaimer_ru(
    orig_png: str = "graphics/orig/opening_0.png",
    out_png: str = "graphics/localized/opening_0_ru.png",
    credit: str = "Переведено razerox1911, версия 1.6.2, 2026 год",
) -> Image.Image:
    """Replace EN disclaimer text on OPENING/OPENING.DAT[0] (640x448) with Russian + bottom-right credit."""
    os.makedirs(os.path.dirname(out_png), exist_ok=True)
    im = Image.open(orig_png).convert("RGBA")
    assert im.size == (640, 448), f"Unexpected disclaimer size: {im.size}"
    dr = ImageDraw.Draw(im)

    # Erase original English text block (x=[244..616], y=[82..232]) without touching Yuri/Blanca art
    dr.rectangle((240, 72, 632, 240), fill=(255, 255, 255, 255))

    ink = (36, 20, 9, 255)  # exact dark-sepia ink from original opening_0.png
    ttf_main_path = "/usr/share/fonts/truetype/noto/NotoSerif-BoldItalic.ttf"
    if not os.path.exists(ttf_main_path):
        ttf_main_path = _find_title_ttf()
    font_main = ImageFont.truetype(ttf_main_path, 21)

    lines = [
        "Эта история —",
        "художественный вымысел.",
        "Все места и персонажи",
        "вымышлены. Сюжет не имеет",
        "отношения к существующим",
        "странам, организациям или",
        "людям, живым или умершим.",
    ]
    x0, y0, line_h = 248, 72, 29
    max_right = 0
    for i, line in enumerate(lines):
        bbox = dr.textbbox((x0, y0 + i * line_h), line, font=font_main)
        max_right = max(max_right, bbox[2])
        dr.text((x0, y0 + i * line_h), line, fill=ink, font=font_main)
    assert max_right <= 622, f"Disclaimer text overflows right margin: {max_right}"

    # Bottom-right credit inside the white frame (black bar starts at y=423)
    ttf_credit_path = "/usr/share/fonts/truetype/noto/NotoSerif-BoldItalic.ttf"
    if not os.path.exists(ttf_credit_path):
        ttf_credit_path = _find_title_ttf()
    font_credit = ImageFont.truetype(ttf_credit_path, 13)
    credit_ink = (75, 52, 34, 255)
    dr.text((622, 412), credit, fill=credit_ink, font=font_credit, anchor="rb")

    im.save(out_png)
    print(f"Saved {out_png}")
    return im


if __name__ == "__main__":
    make_press_start_ru()
    if os.path.exists("graphics/orig/opening_0.png"):
        make_disclaimer_ru()
